from __future__ import annotations

from sonu_core.voice.listener import VoiceListener, contains_wake


class FakeRecorder:
    def record(self):
        return "fake.wav"


class FakeSTT:
    def transcribe(self, path):
        return "check my email"


class FakeTTS:
    def __init__(self):
        self.spoken = []

    def speak(self, text):
        self.spoken.append(text)
        return True


class FakeWake:
    def __init__(self):
        self.closed = False

    def wait_for_wake(self, timeout=None):
        return False

    def close(self):
        self.closed = True


def _listener():
    tts = FakeTTS()
    handler = lambda text: "You have 3 new emails."
    return (
        VoiceListener(
            wake_engine=FakeWake(), recorder=FakeRecorder(), stt=FakeSTT(),
            tts=tts, command_handler=handler,
        ),
        tts,
    )


def test_contains_wake():
    assert contains_wake("hey sonu", "Hey Sonu check mail")
    assert not contains_wake("hey sonu", "hello there")


def test_capture_once_speaks_reply():
    listener, tts = _listener()
    reply = listener._capture_once()
    assert reply == "You have 3 new emails."
    assert tts.spoken == ["You have 3 new emails."]


def test_capture_once_handles_silence():
    listener, tts = _listener()

    class EmptySTT:
        def transcribe(self, path):
            return ""

    listener._stt = EmptySTT()
    reply = listener._capture_once()
    assert reply is None
    assert tts.spoken and "catch" in tts.spoken[0].lower()


def test_start_stop_status():
    listener, _ = _listener()
    listener.start()
    assert listener.status()["running"] is True
    listener.stop()
    assert listener.status()["running"] is False
