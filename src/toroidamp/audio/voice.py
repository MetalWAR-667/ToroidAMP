"""Optional asynchronous playback of ToroidAMP's recorded startup identity."""

import logging
from pathlib import Path
import threading

import sounddevice as sd
import soundfile as sf

from .output_devices import enumerate_output_devices, resolve_output_route
from ..resources import resolve_package_asset

logger = logging.getLogger("toroidamp.voice")

_playback_lock = threading.Lock()
_WELCOME_ASSET = Path("assets/welcome_voice/sample-toroidamp.ogg")


def _resolve_welcome_recording() -> Path | None:
    """Resolve the packaged recording, with a source-checkout fallback."""
    packaged = resolve_package_asset(_WELCOME_ASSET)
    if packaged is not None:
        return packaged

    # In a source checkout, official media lives at the repository root.
    checkout_asset = Path(__file__).resolve().parents[3] / _WELCOME_ASSET
    return checkout_asset if checkout_asset.is_file() else None


class VoiceService:
    """Play the bundled welcome recording without blocking application startup."""

    STARTUP_LINE = "ToroidAMP... It really warps the toroid's ass!"

    def __init__(self, output_device_preference_provider=None):
        self._thread: threading.Thread | None = None
        self._is_speaking = False
        self._closed = threading.Event()
        self._playing = threading.Event()
        self._state_lock = threading.Lock()
        self._output_device_preference_provider = output_device_preference_provider

    @property
    def is_speaking(self) -> bool:
        return self._is_speaking

    def speak_startup_phrase_async(self, phrase: str | None = None) -> None:
        """Start the fixed recording on a worker; ``phrase`` remains for API compatibility."""
        if self._closed.is_set() or (self._thread and self._thread.is_alive()):
            return
        self._thread = threading.Thread(
            target=self._play_welcome_recording,
            name="ToroidAMP-VoiceThread",
            daemon=True,
        )
        self._thread.start()

    def _play_welcome_recording(self) -> None:
        self._is_speaking = True
        playback_lock_held = False
        try:
            recording = _resolve_welcome_recording()
            if recording is None:
                logger.warning("Welcome recording is missing; continuing without voice.")
                return

            # Decode before opening an output stream so a corrupt/unsupported
            # asset fails harmlessly without touching the player's audio path.
            audio, sample_rate = sf.read(recording, dtype="float32", always_2d=True)
            if audio.size == 0:
                logger.warning("Welcome recording is empty; continuing without voice.")
                return
            if not _playback_lock.acquire(timeout=10.0):
                logger.warning("Welcome recording skipped: another voice playback is active.")
                return
            playback_lock_held = True
            preference = None
            if self._output_device_preference_provider is not None:
                try:
                    preference = self._output_device_preference_provider()
                except Exception as exc:
                    logger.warning("Could not read saved output preference for welcome audio: %s", exc)
            devices, inventory_error = enumerate_output_devices()
            if inventory_error:
                logger.warning("Could not enumerate outputs for welcome audio; using System Default: %s", inventory_error)
            route = resolve_output_route(
                preference,
                devices,
                channels=int(audio.shape[1]),
                samplerate=int(sample_rate),
            )
            if route.error:
                logger.warning("Welcome audio has no compatible output route: %s", route.error)
                return
            device = route.device_index
            if route.fallback_reason:
                logger.warning("Welcome audio is using System Default: %s", route.fallback_reason)
            with self._state_lock:
                if self._closed.is_set():
                    return
                self._playing.set()
                try:
                    sd.play(audio, samplerate=sample_rate, device=device)
                except Exception as exc:
                    if device is None:
                        raise
                    logger.warning("Preferred output failed for welcome audio; retrying System Default: %s", exc)
                    route_error = exc
                    try:
                        sd.play(audio, samplerate=sample_rate, device=None)
                    except Exception:
                        self._playing.clear()
                        raise route_error
            sd.wait()
            logger.info("Welcome recording playback completed.")
        except Exception as exc:
            logger.warning("Welcome recording could not be played; continuing normally: %s", exc)
        finally:
            self._playing.clear()
            self._is_speaking = False
            if playback_lock_held:
                _playback_lock.release()

    def close(self) -> None:
        """Stop an active welcome stream and wait for its worker to release resources."""
        with self._state_lock:
            self._closed.set()
            if self._playing.is_set():
                # sounddevice.stop() controls its convenience playback stream;
                # PlayerEngine owns a separate OutputStream and is unaffected.
                try:
                    sd.stop()
                except Exception as exc:
                    logger.debug("Could not stop welcome playback during close: %s", exc)
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join()
