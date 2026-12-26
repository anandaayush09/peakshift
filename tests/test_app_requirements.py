"""The hosted app installs app/requirements.txt, which the image the tests run in never does."""

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_app_installs_the_versions_the_tests_ran_with():
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    locked = {package["name"]: package.get("version") for package in lock["package"]}
    pins = dict(line.split("==") for line in (ROOT / "app" / "requirements.txt").read_text().split())

    assert pins
    assert pins == {name: locked[name] for name in pins}
