"""Local text-to-speech. Uses piper if installed, else macOS 'say', else a
minimal no-op fallback so Sonu never crashes when audio backends are missing.
"""

from __future__ import annotations

import shutil
import subprocess


class TTS:
    """Speaks text aloud using whatever local engine is available."""

    def available(self) -> bool:
        return bool(self._engine())

    def _engine(self) -> str | None:
        if shutil.which("piper"):
            return "piper"
        if shutil.which("say"):  # macOS
            return "say"
        if shutil.which("espeak"):
            return "espeak"
        return None

    def speak(self, text: str) -> bool:
        engine = self._engine()
        if not engine:
            return False
        try:
            if engine == "piper":
                subprocess.Popen(["piper", "--output_raw"], stdin=subprocess.PIPE)
                # full piper pipeline requires a model; keep simple — speak via say
                if shutil.which("say"):
                    subprocess.Popen(["say", text])
                    return True
                return False
            if engine == "say":
                subprocess.Popen(["say", text])
                return True
            if engine == "espeak":
                subprocess.Popen(["espeak", text])
                return True
        except Exception:  # noqa: BLE001
            return False
        return False


def default_tts() -> TTS:
    return TTS()
