# Hyperion secrets workflow

Hyperion uses [sops](https://github.com/getsops/sops) + [age](https://github.com/FiloSottile/age) to keep secrets encrypted at rest in the repo. A single root `.env` is the canonical source; `just bootstrap` decrypts it and writes per-tier files (`backend/.env`, `frontend/.env.local`, `infra/.env`) that each process expects.

See [`SECURITY.md`](SECURITY.md) for why: 4.3 names secrets leakage as a load-bearing threat at Stage A, and §8's living-doc rule treats `.env.example` as an enforcement surface — every Stage B placeholder in it names the SECURITY.md section it protects.

## First-run at a glance

After installing the prerequisite tools (below), four commands get you from a fresh clone to a running dev stack:

```bash
just bootstrap          # 1. verifies tooling, seeds encrypted .env with placeholders
just edit-secrets       # 2. fill in STEAM_API_KEY, STEAM_ID, POSTGRES_PASSWORD, REDIS_PASSWORD
                        #    (`just gen-password` mints one), ENCODER_DIRECTORY and the two journal paths
just bootstrap          # 3. decrypts root .env and splits into per-tier files
just dev                # 4. start services
```

The friction is deliberate. A single-step `just dev` that silently skipped bootstrap would let you run against broken secrets state without knowing. Four loud steps beat one quiet step.

## One-time setup

### 1. Install tools

**macOS:**
```bash
brew install age sops just gitleaks
```

**Windows (PowerShell):**
```powershell
winget install FiloSottile.age
winget install getsops.sops
winget install Casey.Just
winget install Gitleaks.Gitleaks
```

### 2. Generate an age keypair

**macOS / Linux:**
```bash
mkdir -p ~/.config/sops/age
age-keygen -o ~/.config/sops/age/keys.txt
chmod 600 ~/.config/sops/age/keys.txt
```

**Windows (PowerShell):**
```powershell
$ageDir = "$env:APPDATA\sops\age"
New-Item -ItemType Directory -Path $ageDir -Force | Out-Null
age-keygen -o "$ageDir\keys.txt"
```

Your public key is printed on the line beginning `# public key:` inside `keys.txt`. Keep the private key on your machine only; never commit it, never email it.

### 3. Configure `.sops.yaml`

```bash
cp .sops.yaml.example .sops.yaml    # .sops.yaml is per-user and git-ignored
# edit .sops.yaml: replace the whole `age1REPLACE_ME_WITH_YOUR_AGE_PUBLIC_KEY` string
# (including its `age1` prefix) with your age public key
```

### 4. First bootstrap

```bash
just bootstrap
```

On first run with no encrypted `.env`, this creates one from `.env.example`, auto-generates strong values for `SESSION_SECRET`, `NONCE_SECRET`, `CSRF_SECRET` only, encrypts the file in place, and tells you to edit. `POSTGRES_PASSWORD` and `REDIS_PASSWORD` are shared with the datastores and are left empty on purpose: set them in the next step (`just gen-password` prints a suitable value).

### 5. Fill in real values

```bash
just edit-secrets
```

This opens the decrypted `.env` in your `$EDITOR`. Fill in `STEAM_API_KEY`, `STEAM_ID`, `ENCODER_DIRECTORY` (the verified MiniLM `model/` directory), the two `ERASURE_JOURNAL_*` paths, and anything else you want to override from the generated defaults. Connector keys (`PSN_TOKEN_KEY`, `XBOX_*`, `GOG_TOKEN_KEY`) can stay empty; each empty key disables only its own connector. Keys left empty are omitted from the per-tier files so the backend's defaults apply. Save and close; sops re-encrypts on exit.

### 6. Re-bootstrap

```bash
just bootstrap
```

Decrypts `.env`, interpolates `${VAR}` references (so `DATABASE_URL` gets the real `POSTGRES_PASSWORD`), and writes `backend/.env`, `frontend/.env.local`, `infra/.env`. Also installs the pre-commit hook.

### 7. Sanity-check for stale secret state

After the final bootstrap, inspect `git stash list`. A stash created during the migration may still hold pre-migration plaintext secrets. Drop any stale stash:

```bash
git stash list                      # review
git stash drop stash@{N}            # drop the stale one
```

Same principle applies to any backup copies of `backend/.env` you might have made during migration — delete them once the sops-encrypted root is authoritative.

## Daily workflow

`just bootstrap` is idempotent and cheap. `just dev` depends on it, so running `just dev` refreshes per-tier files before starting services. You should not need to invoke `just bootstrap` manually during normal development.

### Editing a secret

```bash
just edit-secrets    # opens decrypted .env in $EDITOR
just bootstrap       # regenerates per-tier files
```

### Rotating a secret

1. Generate the new value in the upstream system (Steam API dashboard, etc.). For `POSTGRES_PASSWORD` / `REDIS_PASSWORD`, run `just gen-password` and copy the output.
2. `just edit-secrets` — paste the new value.
3. `just bootstrap` — per-tier files now carry the new value.
4. Restart dev services if they cached the old value.

### Adding a new env var

1. Add it to `.env.example` at the repo root with an empty value (or dev-safe default).
2. Add the key to the appropriate `*_KEYS` array in `scripts/bootstrap.sh` so it lands in the right per-tier file.
3. If the new var protects a SECURITY.md threat (especially Stage B deferrals), add an explicit `# Protects SECURITY.md §X.Y` comment in `.env.example`. Per [SECURITY.md §8](SECURITY.md#8-maintenance), new env vars without a security cross-reference are a reviewable smell.
4. Commit `.env.example` and `scripts/bootstrap.sh` together; update `.env` separately via `just edit-secrets` + commit.

## Adding a collaborator

1. The collaborator generates their own age keypair (step 2 above) and shares the public key only.
2. Add their public key to `.sops.yaml` under `key_groups.age:`.
3. Re-encrypt the root `.env` for the new recipient list: `just rekey`.
4. Share the updated recipient list (`.sops.yaml` is git-ignored, so each contributor keeps their own copy) and commit the re-encrypted `.env` if you version it.

They can now run `just bootstrap` with their own private key. Revoke by removing their public key and running `just rekey` plus rotating any leaked secrets.

## Pre-commit hook

`just bootstrap` installs `.git/hooks/pre-commit` as a symlink to `scripts/pre-commit.sh` (or a copy on Windows). The hook does two things on every commit:

1. **gitleaks on the staged diff.** Blocks commits that introduce secret-looking strings.
2. **Env drift check.** If any per-tier `.env*` on disk is newer than the encrypted root `.env`, the commit is rejected. Changes must flow root → per-tier, never the reverse.

Edit `scripts/pre-commit.sh` to modify hook behaviour. The symlink in `.git/hooks/` picks up changes automatically; on Windows, re-run `just bootstrap` to refresh the copy.

## Emergency: secret leaked

1. **Rotate the secret in its source system immediately.** Every minute matters. For the Steam API key, visit <https://steamcommunity.com/dev/apikey>, revoke, regenerate.
2. `just edit-secrets` — paste the rotated value.
3. `just bootstrap` — regenerate per-tier files.
4. If the leaked value was committed (even momentarily), rewrite history with `git filter-repo` and force-push. Notify every collaborator to re-clone.
5. If the value only passed through an insecure channel (chat, log, screen share) without being committed, rotating is sufficient.

Never assume a leaked secret is not being exploited. Treat any exposure as compromised.

## Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| `bootstrap error: No age key at …` | Step 2 skipped | Run `age-keygen -o <path>` at the expected path. |
| `No .sops.yaml found` | Step 3 skipped (the file is per-user and not in the repo) | `cp .sops.yaml.example .sops.yaml`, then paste your age public key. |
| `.sops.yaml still has the placeholder recipient` | Step 3 skipped | Edit `.sops.yaml`, paste your age public key, re-run `just bootstrap`. |
| `sops: Failed to get the data key` | Your age public key isn't on the recipient list | Ask the owner to add it via `just rekey`. |
| pre-commit: env drift detected | You edited `backend/.env` directly | Copy the change into the root via `just edit-secrets`, then `just bootstrap`. |
| `sops` can't find `age` | Platform path mismatch | `export SOPS_AGE_KEY_FILE=<absolute path to keys.txt>` (bootstrap sets this automatically; only an issue if running `sops` bare). |
