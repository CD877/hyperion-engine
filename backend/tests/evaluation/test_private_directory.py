import builtins
import importlib
import os
import subprocess
from pathlib import Path

import pytest

from hyperion.evaluation.runner import _output


def test_current_output_does_not_import_frozen_exporter(tmp_path, monkeypatch):
    original = builtins.__import__

    def refuse_legacy(name, *args, **kwargs):
        if name == "evaluation.export_baseline":
            raise AssertionError("current output crossed frozen exporter boundary")
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", refuse_legacy)
    target = tmp_path / "private"
    assert _output(target, tmp_path) == target.resolve()
    assert target.is_dir()


def test_current_helper_verifies_actual_private_access_and_resolves_path(tmp_path):
    helper = importlib.import_module("hyperion.evaluation.private_directory")
    target = tmp_path / "private 'quoted' path"
    result = helper.restrict_private_directory(str(tmp_path / "unused" / ".." / target.name))
    assert result["verified"] is True
    assert target.is_dir() and not (tmp_path / "unused").exists()
    if os.name == "nt":
        script = (
            "$p=$env:HYPERION_TEST_PRIVATE_PATH;"
            "$sid=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value;"
            "$acl=[IO.Directory]::GetAccessControl($p);"
            "if(-not $acl.AreAccessRulesProtected -or @($acl.Access).Count -ne 2){exit 4};"
            "foreach($r in $acl.Access){"
            "$v=$r.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value;"
            "if($v -notin @($sid,'S-1-5-18') -or $r.AccessControlType -ne 'Allow'){exit 5}}"
        )
        checked = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            env={**os.environ, "HYPERION_TEST_PRIVATE_PATH": str(target)},
            capture_output=True,
            check=False,
        )
        assert checked.returncode == 0
    else:
        assert target.stat().st_mode & 0o077 == 0


def test_permission_verification_failure_cannot_return_output_path(tmp_path, monkeypatch):
    helper = importlib.import_module("hyperion.evaluation.private_directory")
    if os.name == "nt":
        monkeypatch.setattr(
            helper.subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 5)
        )
    else:
        chmod = Path.chmod
        monkeypatch.setattr(Path, "chmod", lambda path, mode: chmod(path, mode | 0o077))
    target = tmp_path / "unverified"
    with pytest.raises(RuntimeError, match="verification failed"):
        _output(target, tmp_path)
    assert not list(target.iterdir())


def test_output_path_guards_precede_permissions(tmp_path, monkeypatch):
    existing = tmp_path / "existing"
    existing.mkdir()
    with pytest.raises(ValueError, match="new child"):
        _output(existing, tmp_path)
    with pytest.raises(ValueError, match="new child"):
        _output(tmp_path.parent / "outside", tmp_path)
    link = tmp_path / "link"
    is_symlink = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda path: path == link or is_symlink(path))
    with pytest.raises(ValueError, match="new child"):
        _output(link, tmp_path)
    assert not link.exists()
