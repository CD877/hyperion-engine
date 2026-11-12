"""The operator preview takes declared favourites as arguments (spec 2026-11-11 §7.10)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest


def _load() -> ModuleType:
    path = Path(__file__).resolve().parents[2] / "scripts/preview_runs.py"
    spec = importlib.util.spec_from_file_location("preview_runs", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _parse(*extra: str):
    return _load().build_parser().parse_args(["--steam-id", "101", *extra])


def test_favourite_arg_parses():
    args = _parse("--favourite", "story:367520", "--favourite", "top_five:-12")
    assert tuple(args.favourite) == (("story", 367520), ("top_five", -12))


def test_no_favourite_means_the_owners_saved_favourites_only():
    assert tuple(_parse().favourite) == ()


@pytest.mark.parametrize("value", ["story367520", "nonsense:12", "story:abc", "story:", ":12"])
def test_a_bad_favourite_exits_with_an_argparse_error(value, capsys):
    with pytest.raises(SystemExit) as raised:
        _parse("--favourite", value)
    assert raised.value.code == 2
    assert "--favourite" in capsys.readouterr().err
