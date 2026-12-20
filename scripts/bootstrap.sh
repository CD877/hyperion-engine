#!/usr/bin/env bash
#
# Hyperion bootstrap. Idempotent and cheap — runs on every `just dev`.
# Verifies tooling + age key + .sops.yaml, decrypts the root .env, splits
# it into per-tier files with ${VAR} interpolation, installs pre-commit
# hook. Designed for Git Bash on Windows and bash on macOS/Linux.

set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

log() { printf "bootstrap: %s\n" "$*"; }
warn() { printf "bootstrap warn: %s\n" "$*" >&2; }
err() { printf "bootstrap error: %s\n" "$*" >&2; exit 1; }

# --- OS detection ---
is_windows=false
case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*) is_windows=true ;;
esac

# --- Cross-platform mtime in seconds ---
file_mtime() {
    if stat -c %Y "$1" >/dev/null 2>&1; then
        stat -c %Y "$1"
    elif stat -f %m "$1" >/dev/null 2>&1; then
        stat -f %m "$1"
    else
        echo 0
    fi
}

# --- Tool checks ---
command -v age >/dev/null 2>&1 || err "age not installed. macOS: brew install age. Windows: winget install FiloSottile.age."
command -v sops >/dev/null 2>&1 || err "sops not installed. macOS: brew install sops. Windows: winget install getsops.sops."
command -v gitleaks >/dev/null 2>&1 || warn "gitleaks not installed (required before first commit). macOS: brew install gitleaks. Windows: winget install Gitleaks.Gitleaks."

# --- Age key check ---
if $is_windows; then
    age_key_path="${APPDATA}/sops/age/keys.txt"
else
    age_key_path="${HOME}/.config/sops/age/keys.txt"
fi

if [[ ! -f "$age_key_path" ]]; then
    err "No age key at $age_key_path. Generate with: age-keygen -o \"$age_key_path\" — then chmod 600 and add the public key to .sops.yaml."
fi

# Permission check on Unix; skip on Windows (NTFS ACL defaults are adequate).
if ! $is_windows; then
    perms="$(stat -c '%a' "$age_key_path" 2>/dev/null || stat -f '%Lp' "$age_key_path" 2>/dev/null || echo "")"
    if [[ -n "$perms" && "$perms" != "600" ]]; then
        warn "$age_key_path has permissions $perms; recommended is 600. Fix with: chmod 600 \"$age_key_path\""
    fi
fi

export SOPS_AGE_KEY_FILE="$age_key_path"

# --- .sops.yaml check ---
if [[ ! -f ".sops.yaml" ]]; then
    err "No .sops.yaml found (it is per-user and not tracked). Run: cp .sops.yaml.example .sops.yaml, then replace the whole age1REPLACE_ME_... string with your age public key (grep '^# public key:' \"$age_key_path\"). See docs/secrets.md step 3."
fi

if grep -q "REPLACE_ME_WITH_YOUR_AGE_PUBLIC_KEY" .sops.yaml; then
    err ".sops.yaml still has the placeholder recipient. Edit it and add your age public key (grep '^# public key:' \"$age_key_path\")."
fi

# --- Generate strong defaults for empty machine secrets on first encrypt ---
# Scope is deliberately narrow: SESSION/NONCE/CSRF are machine-only values with
# no human-meaningful form, so auto-generating them avoids weak-secret risk.
# POSTGRES_PASSWORD and REDIS_PASSWORD are shared between app and datastore
# (and in Stage B come from managed-service providers), so they are left
# empty and must be set explicitly via `just edit-secrets`. Use
# `just gen-password` to mint a value to paste in.
generate_defaults() {
    local src="$1"
    local gen
    for key in SESSION_SECRET NONCE_SECRET CSRF_SECRET; do
        if grep -qE "^${key}=$" "$src"; then
            gen="$(openssl rand -base64 48 | tr -d '\n' | tr '/+' '_-' | cut -c1-64)"
            awk -v k="$key" -v v="$gen" '
                BEGIN { FS=OFS="=" }
                $1 == k && $2 == "" { print k "=" v; next }
                { print }
            ' "$src" > "$src.tmp" && mv "$src.tmp" "$src"
        fi
    done
}

# --- First-run: create encrypted .env from example ---
if [[ ! -f ".env" ]]; then
    log "No .env found. Seeding from .env.example (generating random secrets for empty fields)."
    cp .env.example .env
    generate_defaults .env
    sops --encrypt --in-place .env
    log ".env created and encrypted. Run 'just edit-secrets' to fill in STEAM_API_KEY, STEAM_ID, ENCODER_DIRECTORY and the two ERASURE_JOURNAL_* paths, then re-run 'just bootstrap'."
    exit 0
fi

# --- Decrypt, interpolate, split ---
tmp_env="$(mktemp)"
trap 'rm -f "$tmp_env"' EXIT
sops --decrypt .env > "$tmp_env"

# Source decrypted env into this shell so bash expands ${VAR} references.
# shellcheck disable=SC1090
set -a; source "$tmp_env"; set +a

write_tier() {
    local target="$1"; shift
    local tmp
    tmp="$(mktemp)"
    for key in "$@"; do
        # Expand through this shell so DATABASE_URL etc. get ${POSTGRES_PASSWORD}
        # substituted. Unset or empty keys are omitted so the Settings default
        # applies: pydantic rejects `KEY=` for optional integers such as
        # STEAM_ID and XBOX_READER_OPERATOR_STEAM_ID, and `str | None` fields
        # would otherwise read "" instead of None.
        value="${!key:-}"
        [[ -n "$value" ]] || continue
        printf '%s=%s\n' "$key" "$value" >> "$tmp"
    done
    mkdir -p "$(dirname "$target")"
    mv "$tmp" "$target"
    if ! $is_windows; then
        chmod 600 "$target"
    fi
}

# Per-tier split maps — authoritative, matches SECURITY.md §5.4 user-key
# cascade assumptions and the Settings fields in backend/src/hyperion/config.py.
BACKEND_KEYS=(
    ENVIRONMENT FRONTEND_URL
    STEAM_API_KEY STEAM_ID STEAM_OPENID_REALM
    IGDB_CLIENT_ID IGDB_CLIENT_SECRET
    PSN_TOKEN_KEY
    XBOX_TOKEN_KEY XBOX_CLIENT_ID XBOX_CLIENT_SECRET XBOX_REDIRECT_URI
    XBOX_READER_OPERATOR_STEAM_ID
    GOG_TOKEN_KEY
    ENCODER_DIRECTORY ERASURE_JOURNAL_PATH ERASURE_JOURNAL_COPY_PATH
    SESSION_SECRET NONCE_SECRET CSRF_SECRET
    DATABASE_URL REDIS_URL
)
FRONTEND_KEYS=(
    ENVIRONMENT
    NEXT_PUBLIC_API_URL
)
INFRA_KEYS=(
    ENVIRONMENT
    POSTGRES_USER POSTGRES_PASSWORD POSTGRES_DB
    REDIS_PASSWORD
)

write_tier backend/.env "${BACKEND_KEYS[@]}"
write_tier frontend/.env.local "${FRONTEND_KEYS[@]}"
write_tier infra/.env "${INFRA_KEYS[@]}"

log "Wrote backend/.env, frontend/.env.local, infra/.env from root .env."

# --- Install pre-commit hook ---
hook_path="${repo_root}/.git/hooks/pre-commit"
hook_source="${repo_root}/scripts/pre-commit.sh"
if [[ -f "$hook_source" ]]; then
    needs_install=false
    if [[ ! -e "$hook_path" ]]; then
        needs_install=true
    elif [[ "$(file_mtime "$hook_path")" -lt "$(file_mtime "$hook_source")" ]]; then
        needs_install=true
    fi
    if $needs_install; then
        if ! $is_windows; then
            ln -sf "../../scripts/pre-commit.sh" "$hook_path"
        else
            cp "$hook_source" "$hook_path"
        fi
        chmod +x "$hook_path" 2>/dev/null || true
        log "Installed pre-commit hook."
    fi
fi

log "Done."
