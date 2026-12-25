"""Contract between apps/api/config.py and the Cloudflare deployment.

The container only receives settings listed in ``infra/cloudflare/beam-api/config``.
A setting nobody lists would silently keep its code default in production, so
every field must be classified, and every off-by-default switch needs a profile.
"""

import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from apps.api.config import Settings

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "infra/cloudflare/beam-api"
CONFIG_PY = ROOT / "apps/api/config.py"
NAMES = json.loads((PACKAGE / "config/env-names.json").read_text())
FLAGS = json.loads((PACKAGE / "config/flags.json").read_text())


def _off_switches(settings_cls) -> set[str]:
    return {
        name.upper()
        for name, field in settings_cls.model_fields.items()
        if field.annotation is bool and field.default is False
    }


def _not_forwarded(name: str) -> bool:
    return any(
        name.startswith(entry[:-1]) if entry.endswith("*") else name == entry
        for entry in NAMES["notForwarded"]
    )


def _problems(settings_cls) -> list[str]:
    problems = []
    fields = {name.upper() for name in settings_cls.model_fields}
    switches = _off_switches(settings_cls)

    for name in sorted(switches - FLAGS.keys()):
        problems.append(
            f"{name} is a new off-by-default switch. Add ONE line to "
            f"infra/cloudflare/beam-api/config/flags.json: "
            f'"{name}": "all"  (on when FLAG_PROFILE=all), "baseline" (always on) '
            f'or "off: <reason>" (never on).'
        )
    for name in sorted(FLAGS.keys() - switches):
        problems.append(
            f"{name} is in infra/cloudflare/beam-api/config/flags.json but is not a "
            f"`bool = False` setting in apps/api/config.py. Remove or fix that line."
        )
    for name in sorted(fields - switches):
        listed = [
            group for group in ("secrets", "vars", "workerOnly") if name in NAMES[group]
        ] + (["notForwarded"] if _not_forwarded(name) else [])
        if not listed:
            problems.append(
                f"{name} is a new setting. Add ONE line to "
                f"infra/cloudflare/beam-api/config/env-names.json: under \"secrets\" "
                f'(keys, tokens, ids) or "vars" (everything else), or under '
                f'"notForwarded" with a reason.'
            )
        elif len(listed) > 1:
            problems.append(f"{name} is listed more than once in env-names.json: {listed}")
    for name in sorted({*NAMES["secrets"], *NAMES["vars"]} - fields):
        problems.append(
            f"{name} is in infra/cloudflare/beam-api/config/env-names.json but is no "
            f"longer a setting in apps/api/config.py. Remove that line."
        )
    return problems


def _load_settings(path: Path):
    spec = importlib.util.spec_from_file_location("config_copy", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.Settings


def test_every_setting_is_classified():
    problems = _problems(Settings)
    assert not problems, "\n" + "\n".join(problems)


def test_a_new_flag_and_a_new_setting_are_caught(tmp_path):
    """The check above must be able to fail: add both to a copy of config.py."""
    marker = '    app_env: str = "development"\n'
    source = CONFIG_PY.read_text()
    assert source.count(marker) == 1
    copy = tmp_path / "config_copy.py"
    copy.write_text(
        source.replace(
            marker, marker + '    fake_new_enabled: bool = False\n    fake_new_key: str = ""\n'
        )
    )
    problems = _problems(_load_settings(copy))
    assert len(problems) == 2
    assert "FAKE_NEW_ENABLED" in problems[0] and '"FAKE_NEW_ENABLED": "all"' in problems[0]
    assert "FAKE_NEW_KEY" in problems[1] and "env-names.json" in problems[1]


def test_no_flag_is_also_listed_as_a_setting():
    assert not FLAGS.keys() & {*NAMES["secrets"], *NAMES["vars"], *NAMES["workerOnly"]}


def test_nothing_that_looks_like_a_credential_is_a_plain_var():
    """Vars live in a committed file and in plain text on the dashboard."""
    pattern = re.compile(r"(_KEY|_SECRET|_TOKEN|_PASSWORD|_B64|_DSN)$|DATABASE_URL")
    assert [name for name in NAMES["vars"] if pattern.search(name)] == []


def _node(script: str) -> dict:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    out = subprocess.run(
        [node, "--input-type=module", "-e", script],
        capture_output=True, text=True, check=True, timeout=60, cwd=PACKAGE,
    )
    return json.loads(out.stdout)


def test_redirect_uris_and_hosts_match_the_paths_in_config():
    variables = _node(
        'import {readFileSync} from "node:fs"; import {parseJsonc} from "./scripts/jsonc.mjs";'
        'console.log(JSON.stringify(parseJsonc(readFileSync("wrangler.jsonc","utf8")).vars))'
    )
    redirects = {n.upper(): f.default for n, f in Settings.model_fields.items()
                 if n.endswith("_redirect_uri")}
    assert redirects
    # No default in config.py: the API checks it is set when Slack is on.
    assert redirects.pop("SLACK_REDIRECT_URI") == ""
    assert variables["SLACK_REDIRECT_URI"] == "https://api.getbeam.fyi/api/v1/slack/callback"
    for name, default in redirects.items():
        assert variables[name] == "https://api.getbeam.fyi" + urlsplit(default).path
    assert variables["API_BASE_URL"] == "https://api.getbeam.fyi"
    assert variables["APP_ENV"] == "production"


def test_secret_copy_reads_the_same_defaults_as_pydantic():
    """copy-secrets.sh compares Railway values with these defaults."""
    parsed = _node(
        'import {readFileSync} from "node:fs";'
        'import {readDefaults} from "./scripts/config-defaults.mjs";'
        'console.log(JSON.stringify(readDefaults(readFileSync("../../../apps/api/config.py","utf8"))))'
    )
    for name, field in Settings.model_fields.items():
        actual = parsed[name.upper()]
        if isinstance(field.default, bool):
            assert actual == str(field.default).lower(), name
        elif isinstance(field.default, (int, float)):
            assert float(actual) == field.default, name
        elif isinstance(field.default, list):
            assert json.loads(actual) == field.default, name
        else:
            assert actual == (field.default or ""), name


def test_nothing_in_the_deployment_changes_the_schema():
    files = [PACKAGE / "Dockerfile", PACKAGE / "wrangler.jsonc"]
    for folder in ("container", "src", "scripts", "config"):
        files += [p for p in (PACKAGE / folder).iterdir() if p.is_file()]
    assert len(files) > 10
    for path in files:
        assert not re.search(r"alembic|create_all\b", path.read_text()), path


def test_the_entrypoint_is_in_the_docker_build_context():
    lines = (ROOT / ".dockerignore").read_text().split()
    assert "infra/" in lines
    assert lines[-1] == "!infra/cloudflare/beam-api/container/"
