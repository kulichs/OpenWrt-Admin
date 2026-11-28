"""Preklady, volby konfigurace a dokumentace drzi pohromade."""
import json
import re
from pathlib import Path

import yaml

ADDON = Path(__file__).resolve().parents[1] / "openwrt_admin"
APP = ADDON / "app"


def load(lang):
    return json.loads((APP / "i18n" / f"{lang}.json").read_text())


def ph(v) -> set:
    """Promenne {x} v textu nebo v plurálovych tvarech (seznam)."""
    return set(re.findall(r"\{(\w+)\}", " ".join(v) if isinstance(v, list) else str(v)))


def test_i18n_same_keys_and_placeholders():
    cs, en = load("cs"), load("en")
    assert set(cs) == set(en), (set(cs) ^ set(en))
    bad = [k for k in cs if ph(cs[k]) != ph(en[k])]
    assert not bad, bad
    assert all(isinstance(v, (str, list)) for v in [*cs.values(), *en.values()])


def test_i18n_used_keys_exist():
    en = load("en")
    used = set()
    for f in [*APP.glob("*.py"), *(APP / "templates").glob("*.html")]:
        used |= set(re.findall(r"""\bt\(\s*["']([a-z0-9_]+\.[a-z0-9_.]+)["']""", f.read_text()))
    missing = sorted(k for k in used if k not in en and not k.endswith(("_", ".")))   # predpony t("x.y_" ~ promenna)
    assert not missing, missing


def test_config_schema_translations_defaults_docs():
    c = yaml.safe_load((ADDON / "config.yaml").read_text())
    opts, schema = set(c["options"]), set(c["schema"])
    assert opts <= schema
    for lang in ("cs", "en"):
        tr = set(yaml.safe_load((ADDON / "translations" / f"{lang}.yaml").read_text())["configuration"])
        assert schema <= tr, (lang, schema - tr)
    docs = (ADDON / "DOCS.md").read_text()
    assert not [k for k in schema if k not in docs]


def test_version_in_changelog():
    v = yaml.safe_load((ADDON / "config.yaml").read_text())["version"]
    assert f"## {v}\n" in (ADDON / "CHANGELOG.md").read_text()
