"""Static and schema validation tests for the Google WiFi HACS integration."""

from __future__ import annotations

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "googlewifi"


def test_hacs_json_valid() -> None:
    """hacs.json exists and contains required keys."""
    data = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
    assert data["name"] == "Google WiFi"
    assert data["render_readme"] is True


def test_manifest_json_valid() -> None:
    """manifest.json meets hassfest / HACS requirements."""
    data = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
    assert data["domain"] == "googlewifi"
    assert data["config_flow"] is True
    assert data["iot_class"] == "cloud_polling"
    assert data["integration_type"] == "hub"
    assert "gpsoauth==2.0.0" in data["requirements"]
    assert data["version"]


def test_translations_and_strings_valid() -> None:
    """strings.json and translation files are valid JSON with matching top-level keys."""
    strings = json.loads((COMPONENT / "strings.json").read_text(encoding="utf-8"))
    en = json.loads(
        (COMPONENT / "translations" / "en.json").read_text(encoding="utf-8")
    )
    es = json.loads(
        (COMPONENT / "translations" / "es.json").read_text(encoding="utf-8")
    )

    for payload in (strings, en, es):
        assert set(payload.keys()) == {"config", "options", "entity"}
        assert {"user", "reauth_confirm", "reconfigure"} <= set(
            payload["config"]["step"].keys()
        )
        assert {"invalid_auth", "cannot_connect", "no_systems", "unknown"} <= set(
            payload["config"]["error"].keys()
        )


def test_all_python_files_parse_cleanly() -> None:
    """Every Python file in custom_components/googlewifi compiles cleanly."""
    py_files = list(COMPONENT.rglob("*.py"))
    assert len(py_files) >= 10
    for path in py_files:
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
