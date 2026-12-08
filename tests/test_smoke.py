from sonu_core.tasks import TaskStore
from sonu_core.executor import Executor, classify, Risk


def test_imports():
    """Ensure all core modules import cleanly."""
    from sonu_core.chat import fallback_reply  # noqa: F401
    from sonu_core.models import list_local_models  # noqa: F401
    assert TaskStore and Executor  # noqa: B018


def test_classifier_used_by_executor():
    assert classify("ls") is Risk.SAFE
