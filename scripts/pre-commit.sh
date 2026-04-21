#!/usr/bin/env bash
#
# Hyperion pre-commit hook:
#   1. Run gitleaks against the staged diff.
#   2. Reject if any per-tier .env* file on disk is newer than the encrypted
#      root .env (drift check per D7b — changes must flow root → per-tier,
#      never the reverse).
#
# Installed by scripts/bootstrap.sh as a symlink on Unix or a copy on Windows.
# Edit this file, not .git/hooks/pre-commit.

set -euo pipefail

repo_root="$(git rev-parse --show-toplevel)"
cd "$repo_root"

# Cross-platform mtime in seconds.
file_mtime() {
    if stat -c %Y "$1" >/dev/null 2>&1; then
        stat -c %Y "$1"
    elif stat -f %m "$1" >/dev/null 2>&1; then
        stat -f %m "$1"
    else
        echo 0
    fi
}

# --- 1. gitleaks on staged diff ---
if command -v gitleaks >/dev/null 2>&1; then
    if ! gitleaks protect --staged --verbose; then
        printf "\npre-commit: gitleaks found potential secrets in the staged diff.\n" >&2
        printf "pre-commit: fix the finding or add to .gitleaks.toml with justification.\n" >&2
        exit 1
    fi
else
    printf "pre-commit warn: gitleaks not installed; secret scan skipped.\n" >&2
    printf "pre-commit warn: install before next commit (macOS: brew install gitleaks; Windows: winget install Gitleaks.Gitleaks).\n" >&2
fi

# --- 2. Env drift check ---
# If any per-tier .env on disk is newer than the encrypted root .env, it
# means someone edited a per-tier file directly. Those changes won't survive
# the next `just bootstrap`. Block the commit and make them migrate to root.
if [[ -f .env ]]; then
    root_mtime="$(file_mtime .env)"
    for candidate in backend/.env frontend/.env.local infra/.env; do
        if [[ -f "$candidate" ]]; then
            tier_mtime="$(file_mtime "$candidate")"
            if [[ "$tier_mtime" -gt "$root_mtime" ]]; then
                printf "\npre-commit: env drift detected.\n" >&2
                printf "pre-commit: %s is newer than the encrypted root .env.\n" "$candidate" >&2
                printf "pre-commit: per-tier env files must never be edited directly.\n" >&2
                printf "pre-commit: copy your change into the root .env with 'just edit-secrets', then 'just bootstrap' to regenerate per-tier files.\n" >&2
                exit 1
            fi
        fi
    done
fi

exit 0
