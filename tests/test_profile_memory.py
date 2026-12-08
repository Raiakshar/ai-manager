import tempfile
from pathlib import Path

from sonu_core.profile import ProfileStore, DEFAULT_PROFILE
from sonu_core.memory import MemoryStore, extract_facts


def _profile():
    tmp = tempfile.mkdtemp()
    return ProfileStore(Path(tmp) / "profile.json")


def _memory():
    tmp = tempfile.mkdtemp()
    return MemoryStore(Path(tmp) / "memory.json")


def test_profile_default():
    p = _profile()
    prof = p.get()
    assert prof["name"] == ""
    assert set(DEFAULT_PROFILE) <= set(prof)


def test_profile_update_and_persist():
    p = _profile()
    p.update(name="Akshar", preferred_address="Akshar", preferences=["concise"])
    assert p.get()["name"] == "Akshar"
    assert p.display_name() == "Akshar"

    p2 = ProfileStore(p.path)
    assert p2.get()["preferences"] == ["concise"]


def test_display_name_fallback():
    p = _profile()
    p.update(preferred_address="")
    assert p.display_name() == "friend"


def test_memory_remember_recall():
    m = _memory()
    m.remember("project", "SiteSync", kind="fact")
    assert m.recall("project")["value"] == "SiteSync"
    assert m.all_facts()["project"]["kind"] == "fact"


def test_memory_forget_clear():
    m = _memory()
    m.remember("a", "1")
    m.remember("b", "2")
    assert m.forget("a") is True
    assert m.forget("a") is False
    assert set(m.all_facts()) == {"b"}
    m.clear()
    assert m.all_facts() == {}


def test_extract_facts():
    facts = dict(extract_facts("hi, my name is Akshar and I work as a developer"))
    assert facts.get("name") == "Akshar"
    assert facts.get("occupation") == "developer"


def test_extract_facts_none():
    assert extract_facts("what is the weather?") == []


def test_extract_general_my_fact():
    facts = dict(extract_facts("my project is SiteSync"))
    assert facts.get("project") == "sitesync"


def test_extract_skips_stopword_thing():
    facts = dict(extract_facts("my favorite color is blue"))
    assert facts.get("color") == "blue"
