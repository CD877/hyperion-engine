"""Typed access boundary for current private evaluation artifacts; stdlib only."""

import os
import subprocess
from pathlib import Path


def restrict_private_directory(directory: str | os.PathLike[str]) -> dict[str, bool | str]:
    """Set and verify private access before any real history is written."""
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    if directory.is_symlink():
        raise RuntimeError("Private destination cannot be a link")
    if os.name == "nt":
        # Environment passing avoids treating a path as PowerShell code.
        script = (
            "$ErrorActionPreference='Stop';$p=$env:HYPERION_BASELINE_ACL_PATH;"
            "$sid=[Security.Principal.WindowsIdentity]::GetCurrent().User;"
            "$acl=[IO.Directory]::GetAccessControl($p);"
            "$acl.SetAccessRuleProtection($true,$false);"
            "foreach($r in @($acl.Access)){$acl.RemoveAccessRuleSpecific($r)};"
            "foreach($s in @($sid.Value,'S-1-5-18')){"
            "$id=New-Object Security.Principal.SecurityIdentifier($s);"
            "$r=New-Object Security.AccessControl.FileSystemAccessRule("
            "$id,'FullControl','ContainerInherit,ObjectInherit','None','Allow');"
            "$acl.AddAccessRule($r)};"
            "[IO.Directory]::SetAccessControl($p,$acl);"
            "$check=[IO.Directory]::GetAccessControl($p);"
            "if(-not $check.AreAccessRulesProtected){exit 4};"
            "foreach($r in $check.Access){"
            "$v=$r.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value;"
            "if($v -notin @($sid.Value,'S-1-5-18')){exit 5}}"
        )
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            env={**os.environ, "HYPERION_BASELINE_ACL_PATH": str(directory)},
            capture_output=True,
            check=False,
        )
        if result.returncode:
            raise RuntimeError("Private directory ACL verification failed")
        return {"verified": True, "policy": "protected DACL: current account and SYSTEM"}
    directory.chmod(0o700)
    if directory.stat().st_mode & 0o077:
        raise RuntimeError("Private directory permissions verification failed")
    return {"verified": True, "policy": "owner-only directory mode 0700"}
