# Security policy

## Reporting a vulnerability

Please report security problems privately, not in a public issue or pull request.

Use GitHub's private reporting: open the **Security** tab of this repository and choose
**Report a vulnerability**. Include what you found, where in the source it is (file and
line, or the request that shows it), how to reproduce it, and what an attacker could do
with it.

Hyperion is maintained by one person. Reports are read and answered as time allows; the
aim is an acknowledgement within 14 days. There is no bug bounty.

## Scope

- **In scope:** the source on the `main` branch: the FastAPI backend, the sync worker,
  the Next.js frontend, the Compose and image definitions, and the scripts.
- **No public deployment exists.** Hyperion runs as a private build. Please do not probe,
  scan or load-test any host you believe is running it.
- **Out of scope:** findings that need a modified local setup with security controls
  turned off, missing hardening already listed as a known gap in
  [`docs/SECURITY.md`](../docs/SECURITY.md), and third-party services (Steam, PlayStation,
  Xbox, GOG, IGDB) themselves.

## How security is handled here

[`docs/SECURITY.md`](../docs/SECURITY.md) is the full security posture: the threat model,
each implemented defence with the tests that cover it, and the gates that remain open
before any public deployment.
