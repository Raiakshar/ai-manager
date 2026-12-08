from __future__ import annotations

from sonu_core.voice.config import VoiceConfig


def test_defaults(tmp_path):
    cfg = VoiceConfig(tmp_path / "voice.json").get()
    assert cfg["wake_phrase"] == "hey sonu"
    assert cfg["enabled"] is False


def test_set_persists(tmp_path):
    store = VoiceConfig(tmp_path / "voice.json")
    store.set(wake_phrase="jarvis", enabled=True)
    again = VoiceConfig(tmp_path / "voice.json").get()
    assert again["wake_phrase"] == "jarvis"
    assert again["enabled"] is True
