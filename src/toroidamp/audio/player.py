"""
ToroidAMP - Unified Audio Player Engine
Coordinates decoding, crossfade mixing, transport micro-fades, ReplayGain/normalization,
real-time stream output, and analysis handoff.
"""

from enum import Enum, auto
import math
import os
import threading
from typing import Iterable, Optional
import numpy as np
import sounddevice as sd

from .decoders import AudioDecoder, ConventionalDecoder, TrackerDecoder
from .output_devices import enumerate_output_devices, resolve_output_route
from .replaygain import estimate_track_gain, apply_safety_limiter
from .equalizer import BAND_FREQUENCIES_HZ, EqualizerProcessor, EqualizerSettings
from ..analysis.audio_frame import AnalysisHandoff

import logging

logger = logging.getLogger("toroidamp.player")


def select_output_device(query_devices=sd.query_devices):
    """Capability-based legacy policy: prefer PipeWire, otherwise system default."""
    try:
        devices = query_devices()
    except Exception as exc:
        logger.warning("Could not enumerate audio devices, using PortAudio default: %s", exc)
        return None
    for idx, device in enumerate(devices):
        if str(device.get("name", "")).strip().lower() == "pipewire" and int(
            device.get("max_output_channels", 0)
        ) > 0:
            return idx
    return None


class PlaybackState(Enum):
    STOPPED = auto()
    PLAYING = auto()
    PAUSED = auto()


class FadeState(Enum):
    IDLE = auto()
    FADING_IN = auto()
    PLAYING = auto()
    FADING_OUT = auto()


class PlayerEngine:
    """
    Unified production playback engine coordinating audio decoding,
    gapless & crossfade playback, transport micro-fades, loudness normalization,
    real-time output streaming, volume, seeking, and analysis handoff.
    """

    FADE_DURATION_SECONDS = 0.200       # 200 ms standard envelope fade
    MICRO_FADE_DURATION_SECONDS = 0.025 # 25 ms transport micro-fade (DSP-001A)

    def __init__(self, handoff: AnalysisHandoff, custom_tracker_lib_path: str | None = None):
        self.handoff = handoff
        self._custom_tracker_lib_path = custom_tracker_lib_path

        self._conventional_decoder = ConventionalDecoder()
        self._tracker_decoder: TrackerDecoder | None = None
        self._active_decoder: AudioDecoder | None = None

        # Crossfade outgoing decoder (DSP-001B)
        self._outgoing_decoder: AudioDecoder | None = None
        self._crossfade_total_frames: int = 0
        self._crossfade_remaining_frames: int = 0
        self._crossfade_duration: float = 0.0  # 0.0 = OFF, 0.5, 1.0, 1.5, 2.0 (DSP-001B)

        # Loudness normalization & track gain (DSP-001C)
        self._normalization_enabled: bool = False
        self._current_track_gain: float = 1.0
        self._outgoing_track_gain: float = 1.0

        self._state = PlaybackState.STOPPED
        self._fade_state = FadeState.IDLE
        self._fade_envelope: float = 0.0  # 0.0 to 1.0 multiplier
        self._fade_enabled: bool = True
        self._volume: float = 0.8
        self._current_filepath: str = ""
        self._sample_rate: int = 44100
        self._equalizer = EqualizerProcessor(self._sample_rate)
        self._equalizer_reset_pending = False
        self._equalizer_failed = False
        self._equalizer_error_pending = False
        self._equalizer_error_type = ""

        # Micro-fade transition flags (DSP-001A)
        self._pause_requested: bool = False
        self._seek_micro_fade_pending: bool = False

        # Robust decoder failure tracking
        self._generation: int = 0
        self._decoder_failed: bool = False
        self._last_error_generation: int = 0
        self._last_error_path: str = ""
        self._last_error_msg: str = ""

        self._stream: sd.OutputStream | None = None
        self._lock = threading.Lock()
        self._stream_transition_lock = threading.Lock()
        self._position_seconds: float = 0.0
        self._output_device: int | None = None
        self._output_device_preference: dict[str, str] | None = None
        self._active_output_device_identity: dict[str, str] | None = None
        self._output_route_fallback_reason: str | None = None
        self._output_route_error: str | None = None
        self._deferred_stop_pending = False
        self._stream_transitioning = False
        self._stream_release_failed = False

        self._eof_pending: bool = False
        self._pending_seek_seconds: float | None = None

    @property
    def state(self) -> PlaybackState:
        return self._state

    @property
    def output_device_preference(self) -> dict[str, str] | None:
        return dict(self._output_device_preference) if self._output_device_preference else None

    @property
    def active_output_device_identity(self) -> dict[str, str] | None:
        return dict(self._active_output_device_identity) if self._active_output_device_identity else None

    @property
    def output_route_fallback_reason(self) -> str | None:
        return self._output_route_fallback_reason

    @property
    def output_route_error(self) -> str | None:
        return self._output_route_error

    @property
    def equalizer_settings(self) -> EqualizerSettings:
        """Latest requested EQ settings; DSP changes smooth in on playback."""
        return self._equalizer.settings

    @property
    def equalizer_sample_rate(self) -> int:
        return self._equalizer.sample_rate

    def set_equalizer_settings(
        self,
        *,
        band_gains_db: Iterable[float] | None = None,
        preamp_db: float | None = None,
        bypass: bool | None = None,
    ) -> EqualizerSettings:
        """Publish EQ settings from the single application/control thread.

        Coefficients are prepared here, outside the audio callback. The
        processor publishes an immutable snapshot consumed by its callback
        owner without acquiring a control-thread lock.
        """
        return self._equalizer.set_settings(
            band_gains_db=band_gains_db,
            preamp_db=preamp_db,
            bypass=bypass,
        )

    def reset_equalizer(self) -> EqualizerSettings:
        """Restore neutral Flat/bypass defaults without changing playback."""
        return self.set_equalizer_settings(
            band_gains_db=(0.0,) * len(BAND_FREQUENCIES_HZ),
            preamp_db=0.0,
            bypass=True,
        )

    def consume_equalizer_error(self) -> str | None:
        """Consume a one-shot EQ processing error reported from the UI thread."""
        if not self._equalizer_error_pending:
            return None
        self._equalizer_error_pending = False
        return self._equalizer_error_type or "UnknownError"

    @property
    def has_active_output_stream(self) -> bool:
        return self._stream is not None

    @property
    def output_device_change_pending(self) -> bool:
        active_matches_request = self._output_device_preference == self._active_output_device_identity
        if (
            self._output_device_preference is None
            and self._active_output_device_identity is not None
            and self._active_output_device_identity.get("name", "").casefold() == "pipewire"
        ):
            active_matches_request = True  # Preserve the established Linux default route policy.
        return (
            self._stream is not None
            and self._state in (PlaybackState.PLAYING, PlaybackState.PAUSED)
            and not active_matches_request
        )

    def set_output_device_preference(self, identity: dict[str, str] | None) -> None:
        """Store the latest logical request; an open stream is never changed here."""
        with self._lock:
            self._output_device_preference = dict(identity) if identity else None

    @property
    def fade_enabled(self) -> bool:
        return self._fade_enabled

    @fade_enabled.setter
    def fade_enabled(self, enabled: bool) -> None:
        with self._lock:
            self._fade_enabled = bool(enabled)
            if not self._fade_enabled:
                if self._state == PlaybackState.PLAYING:
                    self._fade_state = FadeState.PLAYING
                    self._fade_envelope = 1.0
                else:
                    self._fade_state = FadeState.IDLE
                    self._fade_envelope = 0.0

    @property
    def crossfade_duration(self) -> float:
        return self._crossfade_duration

    @crossfade_duration.setter
    def crossfade_duration(self, duration_seconds: float) -> None:
        with self._lock:
            self._crossfade_duration = max(0.0, min(5.0, float(duration_seconds)))

    @property
    def normalization_enabled(self) -> bool:
        return self._normalization_enabled

    @normalization_enabled.setter
    def normalization_enabled(self, enabled: bool) -> None:
        with self._lock:
            self._normalization_enabled = bool(enabled)
            if self._normalization_enabled and self._current_filepath:
                self._current_track_gain = estimate_track_gain(self._current_filepath)
            else:
                self._current_track_gain = 1.0

    @property
    def current_track_gain(self) -> float:
        return self._current_track_gain

    @property
    def fade_state(self) -> FadeState:
        return self._fade_state

    @property
    def decoder_failed(self) -> bool:
        with self._lock:
            return self._decoder_failed

    def check_and_clear_error(self) -> tuple[bool, str, str]:
        """Thread-safe check and consume of decoder error status."""
        with self._lock:
            if self._decoder_failed:
                failed_path = self._last_error_path
                msg = self._last_error_msg
                self._decoder_failed = False
                return True, failed_path, msg
            return False, "", ""

    def consume_natural_eof(self) -> bool:
        """Thread-safe check-and-clear of the natural-EOF flag."""
        with self._lock:
            if self._eof_pending:
                self._eof_pending = False
                return True
            return False

    @property
    def volume(self) -> float:
        return self._volume

    @volume.setter
    def volume(self, val: float) -> None:
        self._volume = max(0.0, min(1.0, float(val)))

    @property
    def has_loaded_track(self) -> bool:
        """True once a decoder has been loaded for a track (played or not)."""
        with self._lock:
            return self._active_decoder is not None

    @property
    def current_track_title(self) -> str:
        with self._lock:
            if self._active_decoder and not self._decoder_failed:
                try:
                    return self._active_decoder.get_title()
                except Exception:
                    return ""
            return ""

    @property
    def duration(self) -> float:
        with self._lock:
            if self._active_decoder and not self._decoder_failed:
                try:
                    return self._active_decoder.get_duration()
                except Exception:
                    return 0.0
            return 0.0

    @property
    def position(self) -> float:
        with self._lock:
            return self._position_seconds

    @property
    def is_tracker(self) -> bool:
        with self._lock:
            return isinstance(self._active_decoder, TrackerDecoder)

    def _get_tracker_decoder(self) -> TrackerDecoder:
        return TrackerDecoder(self._custom_tracker_lib_path)

    def _create_decoder_for_file(self, filepath: str) -> AudioDecoder:
        ext = os.path.splitext(filepath)[1].lower()
        if ext in [".mod", ".xm", ".it", ".s3m"]:
            return self._get_tracker_decoder()
        return ConventionalDecoder()

    def load(self, filepath: str) -> None:
        """Loads a file and switches to the appropriate decoder."""
        self.stop_immediate()
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"File not found: {filepath}")

        with self._lock:
            self._generation += 1
            self._decoder_failed = False
            self._current_filepath = filepath
            self._close_outgoing_decoder()

            try:
                decoder = self._create_decoder_for_file(filepath)
                decoder.load(filepath)
                self._active_decoder = decoder
                self._sample_rate = decoder.get_sample_rate()
                settings = self._equalizer.settings
                self._equalizer = EqualizerProcessor(self._sample_rate)
                self._equalizer.set_settings(
                    band_gains_db=settings.band_gains_db,
                    preamp_db=settings.preamp_db,
                    bypass=settings.bypass,
                )
                self._equalizer_reset_pending = False
                self._equalizer_failed = False
                self._position_seconds = 0.0
                if self._normalization_enabled:
                    self._current_track_gain = estimate_track_gain(filepath)
                else:
                    self._current_track_gain = 1.0
            except Exception as e:
                self._decoder_failed = True
                self._last_error_generation = self._generation
                self._last_error_path = filepath
                self._last_error_msg = str(e)
                self._active_decoder = None
                logger.error(f"Failed to load audio file '{filepath}': {e}")
                raise

    def load_and_crossfade(self, filepath: str, duration_seconds: Optional[float] = None) -> bool:
        """
        Loads the next track and initiates an equal-power crossfade transition (DSP-001B).
        If crossfade is disabled (duration=0.0 or not playing), falls back to normal load & play.
        """
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"File not found: {filepath}")

        use_normal_load = False
        crossfade_load_failed = False
        with self._lock:
            xf_dur = duration_seconds if duration_seconds is not None else self._crossfade_duration
            if self._state != PlaybackState.PLAYING or self._active_decoder is None or xf_dur <= 0.0:
                use_normal_load = True
            else:
                new_decoder = None
                try:
                    new_decoder = self._create_decoder_for_file(filepath)
                    new_decoder.load(filepath)
                    new_sr = new_decoder.get_sample_rate()

                    # Preserve the existing normal-load fallback at differing
                    # sample rates, but perform it after releasing _lock.
                    if new_sr != self._sample_rate:
                        new_decoder.close()
                        use_normal_load = True
                    else:
                        # Clamp crossfade duration if next track is very short
                        dur = new_decoder.get_duration()
                        if dur > 0.0 and xf_dur > dur * 0.75:
                            xf_dur = max(0.2, dur * 0.5)

                        self._close_outgoing_decoder()
                        self._outgoing_decoder = self._active_decoder
                        self._outgoing_track_gain = self._current_track_gain

                        self._active_decoder = new_decoder
                        self._current_filepath = filepath
                        self._position_seconds = 0.0
                        self._generation += 1

                        if self._normalization_enabled:
                            self._current_track_gain = estimate_track_gain(filepath)
                        else:
                            self._current_track_gain = 1.0

                        self._crossfade_total_frames = max(1, int(xf_dur * self._sample_rate))
                        self._crossfade_remaining_frames = self._crossfade_total_frames

                        logger.info(f"Crossfade initiated ({xf_dur:.2f}s) to: {filepath}")
                        return True
                except Exception as e:
                    if new_decoder is not None:
                        try:
                            new_decoder.close()
                        except Exception:
                            pass
                    logger.warning(f"Crossfade load failed for '{filepath}': {e}. Falling back to standard load.")
                    use_normal_load = True
                    crossfade_load_failed = True

        if use_normal_load:
            self.load(filepath)
            self.play()
            return not crossfade_load_failed

    def play(self) -> None:
        # A fade Stop completes on the callback. Finalize on the caller thread
        # before creating the next stream so the latest preference is resolved.
        self.finalize_deferred_stop()
        with self._lock:
            if self._active_decoder is None or self._decoder_failed:
                return
            if self._stream_transitioning:
                raise RuntimeError("Audio stream is still being released; retry playback after Stop completes.")
            if self._stream_release_failed:
                raise RuntimeError(
                    "Previous audio stream could not be released; refusing to open another stream."
                )

            self._pause_requested = False

            if self._stream is None:
                devices, inventory_error = enumerate_output_devices()
                if inventory_error:
                    logger.warning("Could not enumerate audio outputs; using System Default: %s", inventory_error)
                route = resolve_output_route(
                    self._output_device_preference,
                    devices,
                    samplerate=self._sample_rate,
                )
                if route.error:
                    self._output_route_error = route.error
                    raise RuntimeError(route.error)
                self._output_device = route.device_index
                self._active_output_device_identity = route.device_identity
                self._output_route_fallback_reason = route.fallback_reason
                self._output_route_error = None
                if route.fallback_reason:
                    logger.warning("Using System Default for audio output: %s", route.fallback_reason)

                def open_started_stream(device_index):
                    stream = sd.OutputStream(
                        samplerate=self._sample_rate,
                        channels=2,
                        dtype="float32",
                        callback=self._audio_callback,
                        blocksize=0,
                        device=device_index,
                    )
                    try:
                        stream.start()
                    except Exception:
                        try:
                            stream.close()
                        except Exception:
                            pass
                        raise
                    return stream

                try:
                    self._stream = open_started_stream(self._output_device)
                except Exception as exc:
                    if self._output_device is None:
                        self._output_route_error = str(exc)
                        raise
                    logger.warning("Selected audio output failed to open; retrying System Default: %s", exc)
                    self._output_route_fallback_reason = f"selected device failed to open: {exc}"
                    try:
                        self._stream = open_started_stream(None)
                    except Exception as fallback_exc:
                        self._output_route_error = str(fallback_exc)
                        raise
                    self._output_device = None
                    self._active_output_device_identity = None

            was_paused = (self._state == PlaybackState.PAUSED)
            self._state = PlaybackState.PLAYING

            if was_paused:
                # Resume micro-fade in (DSP-001A)
                self._fade_state = FadeState.FADING_IN
                self._fade_envelope = 0.0
            elif self._fade_enabled:
                self._fade_state = FadeState.FADING_IN
            else:
                self._fade_state = FadeState.PLAYING
                self._fade_envelope = 1.0

    def pause(self) -> None:
        """Pauses playback with a 25 ms micro-fade-out (DSP-001A)."""
        with self._lock:
            if self._state == PlaybackState.PLAYING and self._fade_envelope > 0.05 and not self._decoder_failed and self._active_decoder is not None:
                self._pause_requested = True
                self._fade_state = FadeState.FADING_OUT
            else:
                self._state = PlaybackState.PAUSED
                self._fade_state = FadeState.IDLE
                self._fade_envelope = 0.0

    def stop(self) -> None:
        """Stops playback with a smooth fade-out (standard or 25ms micro-fade)."""
        immediate = False
        with self._lock:
            self._eof_pending = False
            self._pause_requested = False
            if self._state == PlaybackState.PLAYING and self._fade_envelope > 0.05 and not self._decoder_failed and self._active_decoder is not None:
                self._fade_state = FadeState.FADING_OUT
                self._deferred_stop_pending = True
            else:
                immediate = True
        if immediate:
            self._do_stop()


    def stop_immediate(self) -> None:
        """Immediately stops playback stream and resets state."""
        with self._lock:
            self._eof_pending = False
            self._pause_requested = False
        self._do_stop()
        if self._stream_release_failed:
            raise RuntimeError(self._output_route_error or "Audio stream could not be released.")

    def finalize_deferred_stop(self) -> bool:
        """Close/reset a completed user Stop from the application thread."""
        with self._lock:
            if not self._deferred_stop_pending or self._state != PlaybackState.STOPPED:
                return False
        self._do_stop()
        return True

    def _close_outgoing_decoder(self) -> None:
        if self._outgoing_decoder:
            try:
                self._outgoing_decoder.close()
            except Exception:
                pass
            self._outgoing_decoder = None
        self._crossfade_total_frames = 0
        self._crossfade_remaining_frames = 0

    def _do_stop(self) -> None:
        """Stop native output without holding the callback coordination lock."""
        with self._stream_transition_lock:
            with self._lock:
                self._deferred_stop_pending = False
                self._state = PlaybackState.STOPPED
                self._fade_state = FadeState.IDLE
                self._fade_envelope = 0.0
                self._eof_pending = False
                self._pending_seek_seconds = None
                stream = self._stream
                self._stream = None
                self._stream_transitioning = stream is not None
            if stream is not None:
                try:
                    stream.stop()
                except Exception as exc:
                    logger.debug("Audio stream stop failed during cleanup: %s", exc)
                try:
                    stream.close()
                except Exception as exc:
                    logger.warning("Audio stream close failed during cleanup: %s", exc)
                    with self._lock:
                        # Keep ownership visible and block any replacement stream;
                        # shutdown or a later Stop may retry native release.
                        self._stream = stream
                        self._stream_transitioning = False
                        self._stream_release_failed = True
                        self._output_route_error = f"Audio stream could not be released: {exc}"
                    return
            with self._lock:
                self._stream_transitioning = False
                self._close_outgoing_decoder()
                self._stream_release_failed = False
                self._output_route_error = None
                self._active_output_device_identity = None
                self._equalizer.reset_state()
                self._equalizer_reset_pending = False
                self._equalizer_failed = False
                if self._active_decoder and not self._decoder_failed:
                    try:
                        self._active_decoder.seek(0.0)
                    except Exception:
                        pass
                self._position_seconds = 0.0

    def seek(self, target_seconds: float) -> bool:
        """
        Safely seeks the active decoder to target_seconds with micro-fade protection.
        """
        with self._lock:
            if self._decoder_failed or self._active_decoder is None:
                return False

            if self._state == PlaybackState.PLAYING:
                self._pending_seek_seconds = target_seconds
                self._position_seconds = target_seconds
                return True

            try:
                self._active_decoder.seek(target_seconds)
                self._position_seconds = target_seconds
                self._equalizer_reset_pending = True
                return True
            except Exception as e:
                self._decoder_failed = True
                self._last_error_generation = self._generation
                self._last_error_path = self._current_filepath
                self._last_error_msg = f"Seek error: {e}"
                self._state = PlaybackState.STOPPED
                self._fade_state = FadeState.IDLE
                self._fade_envelope = 0.0
                logger.warning(f"Decoder seek failed on '{self._current_filepath}': {e}")
                return False

    def close(self) -> None:
        try:
            self.stop_immediate()
        except RuntimeError as exc:
            logger.error("PlayerEngine cannot safely close decoders while output is active: %s", exc)
            return
        equalizer_error = self.consume_equalizer_error()
        if equalizer_error:
            logger.warning(
                "Equalizer processing failed (%s); playback used the unprocessed signal until shutdown",
                equalizer_error,
            )
        with self._lock:
            self._close_outgoing_decoder()
            if self._conventional_decoder:
                try:
                    self._conventional_decoder.close()
                except Exception:
                    pass
            if self._tracker_decoder:
                try:
                    self._tracker_decoder.close()
                except Exception:
                    pass
            self._active_decoder = None
            self._decoder_failed = False

    def _audio_callback(self, outdata: np.ndarray, frames: int, time_info, status) -> None:
        """
        High-priority real-time audio callback.
        Handles crossfade mixing, sample-accurate micro-fades, ReplayGain/normalization,
        and analysis handoff.
        """
        if self._state != PlaybackState.PLAYING or self._active_decoder is None or self._decoder_failed:
            outdata.fill(0)
            return

        callback_gen = self._generation
        try:
            # 1. Apply pending seek with micro-fade protection (DSP-001A)
            pending_seek = self._pending_seek_seconds
            seek_just_performed = False
            if pending_seek is not None:
                self._pending_seek_seconds = None
                self._close_outgoing_decoder()
                self._active_decoder.seek(pending_seek)
                seek_just_performed = True
                self._equalizer_reset_pending = True

            # 2. Read frames from active decoder
            chunk_in = self._active_decoder.read_frames(frames)
            num_read = len(chunk_in)

            # Pad active chunk to frames if partial
            if num_read < frames:
                padded_in = np.zeros((frames, 2), dtype=np.float32)
                if num_read > 0:
                    padded_in[:num_read] = chunk_in
                chunk_in = padded_in

            # 3. Read and mix outgoing decoder during crossfade (DSP-001B)
            if self._outgoing_decoder is not None and self._crossfade_remaining_frames > 0:
                chunk_out = self._outgoing_decoder.read_frames(frames)
                if len(chunk_out) < frames:
                    padded_out = np.zeros((frames, 2), dtype=np.float32)
                    if len(chunk_out) > 0:
                        padded_out[:len(chunk_out)] = chunk_out
                    chunk_out = padded_out

                # Equal-power crossfade curve: cos(p * pi/2) and sin(p * pi/2)
                total_xf = float(self._crossfade_total_frames)
                p0 = 1.0 - (float(self._crossfade_remaining_frames) / total_xf)
                p1 = 1.0 - (float(max(0, self._crossfade_remaining_frames - frames)) / total_xf)
                progress = np.linspace(p0, p1, frames, dtype=np.float32)[:, None]
                progress = np.clip(progress, 0.0, 1.0)

                g_out = np.cos(progress * (math.pi / 2.0))
                g_in = np.sin(progress * (math.pi / 2.0))

                # Apply track gains and mix
                in_scaled = chunk_in * self._current_track_gain * g_in
                out_scaled = chunk_out * self._outgoing_track_gain * g_out
                playback_pcm = in_scaled + out_scaled

                self._crossfade_remaining_frames -= frames
                if self._crossfade_remaining_frames <= 0:
                    self._close_outgoing_decoder()
            else:
                playback_pcm = chunk_in * self._current_track_gain
                self._close_outgoing_decoder()

        except Exception as e:
            outdata.fill(0)
            with self._lock:
                if self._generation == callback_gen:
                    self._decoder_failed = True
                    self._last_error_generation = callback_gen
                    self._last_error_path = self._current_filepath
                    self._last_error_msg = f"Read error: {e}"
                    self._state = PlaybackState.STOPPED
                    self._fade_state = FadeState.IDLE
                    self._fade_envelope = 0.0
            return

        # 4. End-of-file check
        if num_read == 0 and self._outgoing_decoder is None:
            outdata.fill(0)
            self._state = PlaybackState.STOPPED
            self._fade_state = FadeState.IDLE
            self._fade_envelope = 0.0
            self._eof_pending = True
            return

        # 5. DSP-002B: process the normalized active signal after crossfade
        # mixing, before transport/playback fades and the analysis handoff.
        # Processor state is callback-owned while a stream is active.
        if not self._equalizer_failed:
            pre_equalizer_pcm = playback_pcm
            try:
                if self._equalizer_reset_pending:
                    self._equalizer.reset_state()
                    self._equalizer_reset_pending = False
                playback_pcm = self._equalizer.process(pre_equalizer_pcm)
            except Exception as exc:
                # Fail open for this block and latch EQ off until a safe
                # lifecycle reset. Do not format/log exceptions on PortAudio's
                # callback thread; WindowManager reports the one-shot type.
                playback_pcm = pre_equalizer_pcm
                self._equalizer_failed = True
                self._equalizer_error_type = type(exc).__name__
                self._equalizer_error_pending = True

        # 6. Apply micro-fade in across seek boundary to eliminate click
        if seek_just_performed:
            seek_ramp_len = min(num_read, int(self.MICRO_FADE_DURATION_SECONDS * self._sample_rate))
            if seek_ramp_len > 0:
                seek_ramp = np.linspace(0.0, 1.0, seek_ramp_len, dtype=np.float32)[:, None]
                playback_pcm[:seek_ramp_len] *= seek_ramp

        # 7. Envelope calculation (Standard 200ms or Micro-Fade 25ms)
        envelope_curve = np.empty((frames, 1), dtype=np.float32)

        fade_dur = self.MICRO_FADE_DURATION_SECONDS if (self._pause_requested or not self._fade_enabled) else self.FADE_DURATION_SECONDS
        fade_step = 1.0 / max(0.001, (fade_dur * self._sample_rate))

        if self._fade_state == FadeState.PLAYING and not self._pause_requested:
            envelope_curve[:, 0] = 1.0
            self._fade_envelope = 1.0
        elif self._fade_state == FadeState.IDLE:
            envelope_curve[:, 0] = 0.0
            self._fade_envelope = 0.0
        elif self._fade_state == FadeState.FADING_IN:
            ramp = self._fade_envelope + fade_step * np.arange(1, frames + 1, dtype=np.float64)
            hits = np.flatnonzero(ramp >= 0.9999)
            if hits.size:
                k = int(hits[0])
                envelope_curve[:k, 0] = ramp[:k]
                envelope_curve[k:, 0] = 1.0
                self._fade_envelope = 1.0
                self._fade_state = FadeState.PLAYING
            else:
                envelope_curve[:, 0] = ramp
                self._fade_envelope = float(ramp[-1])
        else:  # FADING_OUT
            ramp = self._fade_envelope - fade_step * np.arange(1, frames + 1, dtype=np.float64)
            hits = np.flatnonzero(ramp <= 0.0001)
            if hits.size:
                k = int(hits[0])
                envelope_curve[:k, 0] = ramp[:k]
                envelope_curve[k:, 0] = 0.0
                self._fade_envelope = 0.0
                self._fade_state = FadeState.IDLE
                if self._pause_requested:
                    self._state = PlaybackState.PAUSED
                    self._pause_requested = False
                else:
                    self._state = PlaybackState.STOPPED
            else:
                envelope_curve[:, 0] = ramp
                self._fade_envelope = float(ramp[-1])

        # Apply envelope to playback PCM
        enveloped_pcm = playback_pcm * envelope_curve

        # 8. Analysis handoff: receives post-mix, post-EQ, post-envelope,
        # leveled signal PRE-USER-VOLUME.
        # Visualizers see actual musical playback dynamics independent of master volume knob
        analysis_pcm = np.zeros_like(outdata)
        if num_read > 0 or self._outgoing_decoder is not None:
            analysis_pcm[:] = enveloped_pcm[:frames]
        self.handoff.push_audio(analysis_pcm)

        # 9. Apply master user volume (self._volume is normalized [0.0, 1.0],
        # so it can only reduce magnitude, never introduce new overs -- the
        # limiter must run on this, the actual final output signal, not on
        # the pre-volume one. Limiting pre-volume was a real bug: source
        # material peaking at exactly 1.0 (common -- many masters hit 0
        # dBFS) triggered the limiter's soft knee unconditionally, shaving
        # ~1.3% off *every* sample regardless of how low the user's volume
        # was set -- work the limiter had no reason to do, since a signal
        # already being scaled down by volume was never going to clip.
        volume_pcm = enveloped_pcm * self._volume

        # 10. Soft safety limiter to prevent overs (> 1.0) in the actual
        # output -- still catches a genuine over from RMS/ReplayGain
        # leveling gain (applied earlier, in `playback_pcm`) combined with
        # a high volume setting; just no longer fires needlessly at low
        # volume or on unboosted full-scale source material.
        outdata[:] = apply_safety_limiter(volume_pcm)

        if num_read > 0:
            self._position_seconds += num_read / float(self._sample_rate)

        # If partial buffer at end of track without active crossfade, mark EOF
        if num_read < frames and self._outgoing_decoder is None:
            self._state = PlaybackState.STOPPED
            self._fade_state = FadeState.IDLE
            self._fade_envelope = 0.0
            self._eof_pending = True
