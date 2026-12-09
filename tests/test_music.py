from __future__ import annotations

from sonu_core.music import SpotifyClient


class FakeSp:
    def __init__(self):
        self.calls = []

    def search(self, q, type, limit):
        return {"tracks": {"items": [{"uri": "spotify:track:1", "name": "Song"}]}}

    def devices(self):
        return {"devices": [{"id": "dev1", "is_active": True}]}

    def start_playback(self, **kwargs):
        self.calls.append(("start", kwargs))

    def pause_playback(self):
        self.calls.append(("pause",))

    def next_track(self):
        self.calls.append(("next",))


def test_play_starts_track():
    sp = FakeSp()
    client = SpotifyClient(sp=sp)
    result = client.play("Song")
    assert result["ok"] is True
    assert result["playing"] == "Song"
    assert sp.calls[0][0] == "start"
    assert sp.calls[0][1]["uris"] == ["spotify:track:1"]


def test_pause_next_resume():
    sp = FakeSp()
    client = SpotifyClient(sp=sp)
    assert client.pause()["ok"] is True
    assert client.next()["ok"] is True
    assert client.resume()["ok"] is True
    assert [c[0] for c in sp.calls] == ["pause", "next", "start"]


def test_unconfigured_is_graceful(monkeypatch, tmp_path):
    monkeypatch.setenv("SONU_HOME", str(tmp_path))
    client = SpotifyClient()
    assert client.available() is False
    result = client.play("anything")
    assert result["ok"] is False
    assert "error" in result
