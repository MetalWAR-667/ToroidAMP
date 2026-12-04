"""LINUX-TTS-001 is superseded by AUDIO-QOL-001's recorded welcome."""

from pathlib import Path

from toroidamp.audio.voice import VoiceService


def test_recorded_welcome_is_platform_independent_and_contains_no_tts_engine():
    source = Path(__file__).resolve().parents[1] / "src/toroidamp/audio/voice.py"
    assert "pyttsx3" not in source.read_text(encoding="utf-8")
    assert callable(VoiceService().speak_startup_phrase_async)
