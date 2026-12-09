"""Spotify playback control via the Spotify Web API (spotipy, optional)."""

from __future__ import annotations

import json
import os
from pathlib import Path

SCOPE = "user-modify-playback-state user-read-playback-state"


def _home() -> Path:
    return Path(os.environ.get("SONU_HOME", str(Path.home() / ".sonu")))


def load_config() -> dict:
    try:
        return json.loads((_home() / "spotify.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


class SpotifyClient:
    def __init__(self, sp=None):
        if sp is not None:
            self._sp = sp
            self._error = None
            return
        self._sp, self._error = self._build()

    def _build(self):
        cfg = load_config()
        if not (cfg.get("client_id") and cfg.get("client_secret")):
            return None, "Spotify isn't set up yet."
        try:
            from spotipy import Spotify
            from spotipy.oauth2 import SpotifyOAuth

            auth = SpotifyOAuth(
                client_id=cfg["client_id"],
                client_secret=cfg["client_secret"],
                redirect_uri=cfg.get("redirect_uri", "http://127.0.0.1:8888/callback"),
                scope=SCOPE,
                cache_path=str(_home() / "spotify_cache"),
            )
            return Spotify(auth_manager=auth), None
        except Exception as e:  # noqa: BLE001
            return None, f"Spotify setup error: {e}"

    def available(self) -> bool:
        return self._sp is not None

    def _device(self):
        try:
            devices = self._sp.devices().get("devices", [])
            for d in devices:
                if d.get("is_active"):
                    return d["id"]
            if devices:
                return devices[0]["id"]
        except Exception:  # noqa: BLE001
            return None
        return None

    def play(self, query: str) -> dict:
        if not self._sp:
            return {"ok": False, "error": self._error}
        try:
            res = self._sp.search(q=query, type="track", limit=1)
            items = res.get("tracks", {}).get("items", [])
            if not items:
                return {"ok": False, "error": "No track found."}
            track = items[0]
            kwargs = {"uris": [track["uri"]]}
            device = self._device()
            if device:
                kwargs["device_id"] = device
            self._sp.start_playback(**kwargs)
            return {"ok": True, "playing": track.get("name", "")}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"Spotify playback failed: {e}"}

    def pause(self) -> dict:
        if not self._sp:
            return {"ok": False, "error": self._error}
        try:
            self._sp.pause_playback()
            return {"ok": True}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def resume(self) -> dict:
        if not self._sp:
            return {"ok": False, "error": self._error}
        try:
            self._sp.start_playback()
            return {"ok": True}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def next(self) -> dict:
        if not self._sp:
            return {"ok": False, "error": self._error}
        try:
            self._sp.next_track()
            return {"ok": True}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}
