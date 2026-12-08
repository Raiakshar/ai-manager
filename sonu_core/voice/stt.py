"""Local speech-to-text. Uses faster-whisper (or speech_recognition) if it is
installed, otherwise returns a graceful "not available" so the API stays up.
"""

from __future__ import annotations

from pathlib import Path


class STT:
    """Transcribes an audio file to text using a local whisper engine."""

    def __init__(self):
        self._stt = None
        try:
            from faster_whisper import WhisperModel  # type: ignore
            self._stt = WhisperModel("base", device="cpu", compute_type="int8")
            self.engine = "faster-whisper"
        except Exception:  # noqa: BLE001
            try:
                import speech_recognition as sr  # type: ignore
                self._stt = sr.Recognizer()
                self.engine = "speech-recognition"
            except Exception:  # noqa: BLE001
                self._stt = None
                self.engine = "unavailable"

    def available(self) -> bool:
        return self._stt is not None

    def transcribe(self, audio_path: str | Path) -> str | None:
        if not self.available():
            return None
        try:
            if self.engine == "faster-whisper":
                segments, _info = self._stt.transcribe(str(audio_path))
                return "".join(s.text for s in segments).strip()
            if self.engine == "speech-recognition":
                import speech_recognition as sr
                with sr.AudioFile(str(audio_path)) as src:
                    audio = self._stt.record(src)
                return self._stt.recognize_google(audio)  # not fully local fallback
        except Exception:  # noqa: BLE001
            return None
        return None


def default_stt() -> STT:
    return STT()
