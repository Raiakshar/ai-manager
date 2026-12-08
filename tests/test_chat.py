from sonu_core.chat import fallback_reply


def test_fallback_greeting():
    assert "Hello" in fallback_reply("Hi")


def test_fallback_task_hint():
    assert "task" in fallback_reply("add a task").lower()


def test_fallback_echo():
    assert "hello world" in fallback_reply("hello world")
