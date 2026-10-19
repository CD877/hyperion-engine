# Home-LAN access to the private package

The private package listens on loopback only. This runbook is the explicit, reversible opt-in
that lets other devices on the same home network open it over plain HTTP. It is not a public
exposure and must never be used on a network you do not control; see `docs/SECURITY.md` §2.

## What changes

One knob, `PRIVATE_BIND_HOST` in the protected Compose env (`compose.env`). It defaults to
`127.0.0.1`. Set it to the PC's own private IPv4 address (RFC 1918, for example `192.168.1.50`)
and the API and web ports are published on that address instead of loopback. Wildcards
(`0.0.0.0`), public addresses, names and IPv6 are refused by `scripts/private-config-check.py`.

Because browsers must reach the API by the same address, the browser-facing URLs move with it:

| file | key | loopback (default) | LAN |
|---|---|---|---|
| compose.env | `PRIVATE_BIND_HOST` | `127.0.0.1` | `192.168.1.50` |
| compose.env | `PRIVATE_API_URL` | `http://127.0.0.1:8000` | `http://192.168.1.50:8000` |
| runtime.env | `FRONTEND_URL` | `http://127.0.0.1:3000` | `http://192.168.1.50:3000` |
| runtime.env | `STEAM_OPENID_REALM` | `http://127.0.0.1:8000` | `http://192.168.1.50:8000` |
| runtime.env | `STEAM_OPENID_RETURN_TO` | `…/auth/steam/callback` on the API URL | same, on the LAN API URL |
| runtime.env | `XBOX_REDIRECT_URI` (if set) | `…/connections/xbox/callback` on the API URL | see the Xbox caveat below |

The validator refuses any mixed state (LAN bind with a loopback URL or the reverse), so the
package cannot start half-switched.

## Procedure (operator, on the PC)

1. Find the PC's LAN address (`ipconfig`, the adapter on your home network, not the WSL or
   virtual ones) and give it a DHCP reservation on the router so it does not change.
2. Edit the protected files: set the six values in the table above. Do not print them.
3. The web image bakes `NEXT_PUBLIC_API_URL` at build time, so rebuild it with the LAN URL,
   then pin the new digest in `PRIVATE_WEB_IMAGE`. The backend image is unchanged.
4. Allow inbound TCP 3000 and 8000 from the local subnet only, on the Private firewall
   profile, in an elevated PowerShell:
   `New-NetFirewallRule -DisplayName "Hyperion LAN" -Direction Inbound -Protocol TCP -LocalPort 3000,8000 -RemoteAddress LocalSubnet -Profile Private -Action Allow`
   Confirm the network itself is classed Private in Windows, or the rule will not apply.
5. `PRIVATE_ENV_FILE=… bash scripts/private-up.sh`; the banner prints the LAN URLs.
   `scripts/private-smoke.sh` checks readiness against `PRIVATE_API_URL`.
6. On another device: `http://192.168.1.50:3000`.

To go back, restore the six loopback values, rebuild the web image once more, and remove the
firewall rule (`Remove-NetFirewallRule -DisplayName "Hyperion LAN"`).

## Caveats

- Plain HTTP on the LAN: the session cookie stays non-Secure (`SESSION_COOKIE_SECURE=false`).
  Fine on a home network you control; not acceptable beyond it. Public exposure keeps every
  `docs/SECURITY.md` §7 gate.
- **Xbox sign-in:** Microsoft Entra accepts `http://` redirect URIs only for `localhost` and
  `127.0.0.1`; any other host must be `https://`. So with a LAN bind, `XBOX_REDIRECT_URI`
  cannot be the LAN address over HTTP. Do the one-time Xbox connect on the PC itself with the
  loopback configuration, or add TLS (not covered here). Steam OpenID has no such rule.
- Docker Desktop publishes host ports through its own proxy; if a device still cannot connect
  after the firewall rule, check that the Windows network profile is Private.
