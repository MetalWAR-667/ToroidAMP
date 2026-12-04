"""Focused contracts for the recorded asynchronous startup welcome."""

from pathlib import Path
import threading
import time
from unittest.mock import patch

import numpy as np

from toroidamp.audio.voice import VoiceService, _resolve_welcome_recording
from toroidamp.audio.output_devices import OutputDevice

REPO_ROOT = Path(__file__).resolve().parents[1]
WELCOME = REPO_ROOT / "assets" / "welcome_voice" / "sample-toroidamp.ogg"


def _play_with_mocked_audio(service):
    service._output_device_preference_provider = lambda: {"name": "Mock output", "host_api": "Mock API"}
    with patch("toroidamp.audio.voice.enumerate_output_devices", return_value=([OutputDevice(7, "Mock output", "Mock API")], None)), patch(
        "toroidamp.audio.voice.sd.check_output_settings"
    ), patch("toroidamp.audio.voice.sd.play") as play, patch(
        "toroidamp.audio.voice.sd.wait"
    ) as wait:
        service.speak_startup_phrase_async()
        service._thread.join(timeout=2)
    return play, wait


def test_recording_is_decodable_and_resolved_from_source_checkout():
    import soundfile as sf

    assert WELCOME.is_file()
    info = sf.info(WELCOME)
    audio, sample_rate = sf.read(WELCOME, dtype="float32", always_2d=True)
    assert info.format == "OGG" and info.subtype == "VORBIS"
    assert audio.size and sample_rate == info.samplerate
    assert _resolve_welcome_recording() == WELCOME


def test_welcome_uses_recorded_pcm_asynchronously_without_tts_or_music_autoplay():
    service = VoiceService()
    play, wait = _play_with_mocked_audio(service)
    assert play.call_count == wait.call_count == 1
    args, kwargs = play.call_args
    assert args[0].ndim == 2
    assert kwargs["samplerate"] == 22050
    assert kwargs["device"] == 7
    assert not service.is_speaking

    startup = (REPO_ROOT / "src/toroidamp/__main__.py").read_text(encoding="utf-8")
    voice = (REPO_ROOT / "src/toroidamp/audio/voice.py").read_text(encoding="utf-8")
    assert "pyttsx3" not in voice and "_synthesize_and_play" not in voice
    assert "window_manager.load_and_play(cli_files[0])" in startup
    assert startup.index("window_manager.load_and_play(cli_files[0])") < startup.rindex(
        "_start_welcome_if_enabled("
    )
    assert "window_manager.session_state.play_welcome_announcement" in startup
    assert "def _start_welcome_if_enabled" in startup
    assert "player.play(" not in startup


def test_missing_or_corrupt_recording_fails_without_opening_audio_output():
    for resolved in (None, WELCOME):
        service = VoiceService()
        with patch("toroidamp.audio.voice._resolve_welcome_recording", return_value=resolved), patch(
            "toroidamp.audio.voice.sf.read", side_effect=RuntimeError("invalid OGG")
        ), patch("toroidamp.audio.voice.sd.play") as play:
            service.speak_startup_phrase_async()
            service._thread.join(timeout=2)
        play.assert_not_called()
        assert not service.is_speaking


def test_close_interrupts_active_welcome_and_joins_worker():
    service = VoiceService()
    entered_wait = threading.Event()
    stopped = threading.Event()

    def wait_for_stream():
        entered_wait.set()
        stopped.wait(timeout=2)

    with patch("toroidamp.audio.voice.enumerate_output_devices", return_value=([], None)), patch(
        "toroidamp.audio.voice.sd.check_output_settings"
    ), patch("toroidamp.audio.voice.sf.read", return_value=(np.zeros((16, 2), dtype=np.float32), 22050)), patch(
        "toroidamp.audio.voice.sd.play"
    ), patch("toroidamp.audio.voice.sd.wait", side_effect=wait_for_stream), patch(
        "toroidamp.audio.voice.sd.stop", side_effect=lambda: stopped.set()
    ) as stop:
        service.speak_startup_phrase_async()
        assert entered_wait.wait(timeout=1)
        service.close()
        stop.assert_called_once()
    assert service._thread is not None and not service._thread.is_alive()
    assert not service.is_speaking


def test_frozen_asset_resolution_and_shared_device_policy():
    packaged = Path("C:/frozen/_internal/toroidamp/assets/welcome_voice/sample-toroidamp.ogg")
    with patch("toroidamp.audio.voice.resolve_package_asset", return_value=packaged):
        assert _resolve_welcome_recording() == packaged

    spec = (REPO_ROOT / "packaging/toroidamp.spec").read_text(encoding="utf-8")
    dependencies = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '"toroidamp/assets/welcome_voice"' in spec
    assert "pyttsx3" not in dependencies and "pywin32>=" not in dependencies
    assert "comtypes>=" not in dependencies
