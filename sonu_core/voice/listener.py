"""Always-on voice listener: wake word + hotkey -> record -> STT -> handler.

Real audio engines (vosk/sounddevice/pynput) are optional. They are imported
lazily in build_listener so the rest of Sonu works when they are absent. The
core VoiceListener is dependency-injected and unit-tested with fakes.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path


def contains_wake(phrase: str, text: str) -> bool:
    if not phrase or not text:
        return False
    return phrase.lower().strip() in text.lower()


class VoiceListener:
    def __init__(self, *, wake_engine, recorder, stt, tts, command_handler,
                 hotkey=None, wake_phrase: str = "hey sonu"):
        self._wake_engine = wake_engine
        self._recorder = recorder
        self._stt = stt
        self._tts = tts
        self._command_handler = command_handler
        self._hotkey = hotkey
        self._wake_phrase = wake_phrase
        self._running = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def status(self) -> dict:
        return {
            "running": self._running,
            "wake_phrase": self._wake_phrase,
            "hotkey": getattr(self._hotkey, "combo", None),
        }

    def start(self) -> dict:
        if self._running:
            return self.status()
        self._running = True
        self._stop.clear()
        if self._hotkey is not None:
            self._hotkey.start(self.trigger)
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self.status()

    def stop(self) -> dict:
        self._running = False
        self._stop.set()
        if self._hotkey is not None:
            self._hotkey.stop()
        if self._wake_engine is not None:
            self._wake_engine.close()
        return self.status()

    def trigger(self) -> str | None:
        try:
            return self._capture_once()
        except Exception:  # noqa: BLE001
            return None

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                if self._wake_engine.wait_for_wake(timeout=1.0):
                    self._capture_once()
            except Exception:  # noqa: BLE001
                time.sleep(0.5)

    def _capture_once(self) -> str | None:
        path = self._recorder.record()
        text = self._stt.transcribe(path)
        if not text:
            self._tts.speak("I didn't catch that.")
            return None
        reply = self._command_handler(text)
        if reply:
            self._tts.speak(reply)
        return reply


class _VoskWakeEngine:
    def __init__(self, wake_phrase: str, model_path: str = ""):
        import queue

        import numpy as np  # noqa: F401
        import sounddevice as sd
        from vosk import KaldiRecognizer, Model

        self._sd = sd
        self._queue = queue
        self._wake = wake_phrase.lower().strip()
        model = Model(model_path) if model_path else Model(lang="en-us")
        self._rec = KaldiRecognizer(model, 16000)

    def wait_for_wake(self, timeout=None) -> bool:
        import json

        q = self._queue.Queue()

        def _cb(indata, frames, time_info, status):  # noqa: ANN001
            q.put(bytes(indata))

        with self._sd.RawInputStream(samplerate=16000, blocksize=8000,
                                     dtype="int16", channels=1, callback=_cb):
            while True:
                data = q.get()
                if self._rec.AcceptWaveform(data):
                    text = json.loads(self._rec.Result()).get("text", "")
                    if self._wake in text:
                        return True
                else:
                    partial = json.loads(self._rec.PartialResult()).get("partial", "")
                    if self._wake in partial:
                        return True

    def close(self) -> None:
        return None


class _MicRecorder:
    def __init__(self, max_seconds: float = 8.0, silence_seconds: float = 1.2):
        self.max_seconds = max_seconds
        self.silence_seconds = silence_seconds

    def record(self) -> Path:
        import wave

        import numpy as np
        import sounddevice as sd

        fs = 16000
        frames = []
        silent = 0
        total = 0
        block = int(fs * 0.1)
        with sd.InputStream(samplerate=fs, channels=1, dtype="int16") as stream:
            while total < self.max_seconds * fs:
                data, _ = stream.read(block)
                frames.append(data.copy())
                total += block
                if float(np.abs(data).mean()) < 200:
                    silent += block
                    if silent > self.silence_seconds * fs and total > fs:
                        break
                else:
                    silent = 0
        path = Path.home() / ".sonu" / "command.wav"
        path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(fs)
            for frame in frames:
                wf.writeframes(frame.tobytes())
        return path


class _Hotkey:
    def __init__(self, combo: str):
        self.combo = combo

    def start(self, callback) -> None:
        from pynput import keyboard

        self._listener = keyboard.GlobalHotKeys({self.combo: callback})
        self._listener.start()

    def stop(self) -> None:
        listener = getattr(self, "_listener", None)
        if listener is not None:
            listener.stop()


def voice_deps_available() -> bool:
    try:
        import numpy  # noqa: F401
        import sounddevice  # noqa: F401
        import vosk  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def build_listener(config: dict, stt, tts, command_handler):
    if not voice_deps_available():
        return None
    try:
        wake = _VoskWakeEngine(config.get("wake_phrase", "hey sonu"),
                               config.get("model_path", ""))
        recorder = _MicRecorder()
        hotkey = None
        try:
            import pynput  # noqa: F401
            hotkey = _Hotkey(config.get("hotkey", "<cmd>+<shift>+s"))
        except Exception:  # noqa: BLE001
            hotkey = None
        return VoiceListener(
            wake_engine=wake, recorder=recorder, stt=stt, tts=tts,
            command_handler=command_handler, hotkey=hotkey,
            wake_phrase=config.get("wake_phrase", "hey sonu"),
        )
    except Exception:  # noqa: BLE001
        return None
