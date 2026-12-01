"""Use the real Hermes YAML API, with PyYAML unavailable (not a parser stub)."""

import importlib
import sys

import pytest

from conftest import MEMORY, read_entries
from memory_tidy import store
from memory_tidy.service import Settings, periodic_check, tool_apply


@pytest.fixture
def public_yaml_only(monkeypatch):
    # Also guard this regression on developer machines that happen to have PyYAML.
    monkeypatch.setitem(sys.modules, "yaml", None)
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("yaml")
    import hermes_yaml

    calls = []
    real_load = hermes_yaml.safe_load

    def tracked_load(stream):
        calls.append(True)
        return real_load(stream)

    monkeypatch.setattr(hermes_yaml, "safe_load", tracked_load)
    # Neither private fallback should be needed, even for the active test home.
    monkeypatch.setitem(sys.modules, "tools.write_approval", None)
    monkeypatch.setitem(sys.modules, "hermes_cli.config", None)
    return calls


def remove(home):
    return tool_apply({"actions": [{"action": "remove", "target": "memory", "index": 0}],
                       "dry_run": False}, Settings(), home)


def test_pure_remove_without_pyyaml(home, public_yaml_only):
    assert store.read_limits(home) == {"memory": 2000, "user": 1500}
    assert remove(home)["status"] == "applied"
    assert read_entries(home) == MEMORY[1:]
    assert len(public_yaml_only) >= 2


@pytest.mark.parametrize("config", ["memory:\n  write_approval: true\n", "memory: [unclosed\n"])
def test_approval_and_malformed_fail_closed(home, public_yaml_only, config):
    (home / "config.yaml").write_text(config, encoding="utf-8")
    assert store.write_approval_enabled(home, "memory") is True
    assert remove(home)["status"] == "needs_user"
    assert read_entries(home) == MEMORY
    assert not (home / "memory-tidy" / "backups").exists()
    assert public_yaml_only


def test_configured_limits_are_enforced_without_pyyaml(home, public_yaml_only):
    (home / "config.yaml").write_text(
        "memory:\n  memory_char_limit: 6000\n  user_char_limit: 5000\n", encoding="utf-8")
    assert store.read_limits(home) == {"memory": 6000, "user": 5000}
    # A valid pure removal must use the actual budget, not the lower defaults.
    (home / "memories" / "MEMORY.md").write_text(
        MEMORY[0] + "\n§\n" + "Unique preference. " * 200, encoding="utf-8")
    result = remove(home)
    assert result["status"] == "applied"
    assert result["files"]["memory"]["limit"] == 6000
    assert result["files"]["user"]["limit"] == 5000
    (home / "config.yaml").write_text(
        "memory:\n  memory_char_limit: 100\n  user_char_limit: 90\n", encoding="utf-8")
    assert store.read_limits(home) == {"memory": 100, "user": 90}
    # Existing over-budget files may shrink, but may not grow past the actual limit.
    path = home / "memories" / "MEMORY.md"
    path.write_text("Brief note.", encoding="utf-8")
    before = path.read_bytes()
    result = tool_apply({"actions": [{"action": "add", "target": "memory",
                                       "text": "Another preference. " * 4}]}, Settings(), home)
    assert result["status"] == "dry_run"
    result = tool_apply({"actions": [{"action": "add", "target": "memory",
                                       "text": "Another preference. " * 5}]}, Settings(), home)
    assert result["status"] == "refused"
    assert path.read_bytes() == before


def test_auto_exact_works_without_pyyaml(home, public_yaml_only):
    note = periodic_check(Settings(overrides={"auto_apply_exact": True, "usage_threshold": 1}),
                          home, now=5)
    assert note
    assert MEMORY[0] not in read_entries(home)


def test_missing_config_uses_defaults_without_private_fallbacks(home, public_yaml_only):
    (home / "config.yaml").unlink()
    assert store.write_approval_enabled(home, "memory") is False
    assert store.read_limits(home) == store.DEFAULT_LIMITS
