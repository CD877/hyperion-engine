"""Route-level tests for /recommend/decision-report + /recommend/feedback.

Mirrors `tests/security/test_recommend_skeleton.py` for security invariants
(SECURITY.md §4.4 + §4.7): auth, CSRF, session-only steam_id, quota.

Feedback persistence uses the real generation-fenced SQL transaction.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from hyperion.config import get_settings
from hyperion.security.csrf import mint_token
from tests.auth_helpers import issue_session

pytestmark = pytest.mark.usefixtures("account_sessions")

_VALID_REPORT_BODY = {"mode": "playstyle", "limit_per_section": 5}
_VALID_FEEDBACK_BODY = {
    "app_id": 730,
    "mode": "playstyle",
    "rank": 0,
    "score": 0.85,
    "verdict": "BUY_OR_WISHLIST",
    "shown_reason": "Matches your Strategy preference",
    "user_action": "interested",
}


async def _login(api_client: AsyncClient, steam_id: int) -> str:
    settings = get_settings()
    attrs = await issue_session(steam_id=steam_id)
    api_client.cookies.set(settings.session_cookie_name, attrs["value"])
    return mint_token(attrs["value"])


# ---------------------------------------------------------------------------
# /recommend/decision-report — auth + CSRF + session-only steam_id + quota
# ---------------------------------------------------------------------------


async def test_decision_report_requires_auth(api_client: AsyncClient) -> None:
    r = await api_client.post("/recommend/decision-report", json=_VALID_REPORT_BODY)
    assert r.status_code == 401


async def test_decision_report_requires_csrf(api_client: AsyncClient) -> None:
    await _login(api_client, steam_id=101)
    r = await api_client.post("/recommend/decision-report", json=_VALID_REPORT_BODY)
    assert r.status_code == 403


# Actual saved-report identity/quota/shape/parity lives in data/test_run_routes.py.
# These auth and unverified-feedback checks remain against the real guarded SQL fixture.

# ---------------------------------------------------------------------------
# /recommend/feedback — auth + CSRF + validation + persist
# ---------------------------------------------------------------------------


async def test_feedback_requires_auth(api_client: AsyncClient) -> None:
    r = await api_client.post("/recommend/feedback", json=_VALID_FEEDBACK_BODY)
    assert r.status_code == 401


async def test_feedback_requires_csrf(api_client: AsyncClient) -> None:
    await _login(api_client, steam_id=101)
    r = await api_client.post("/recommend/feedback", json=_VALID_FEEDBACK_BODY)
    assert r.status_code == 403


async def test_feedback_rejects_invalid_user_action(api_client: AsyncClient) -> None:
    token = await _login(api_client, steam_id=202)
    body = {**_VALID_FEEDBACK_BODY, "user_action": "definitely_not_allowed"}
    r = await api_client.post("/recommend/feedback", json=body, headers={"X-CSRF-Token": token})
    assert r.status_code == 422
    assert "user_action" in r.json()["detail"]


async def test_feedback_rejects_invalid_mode(api_client: AsyncClient) -> None:
    token = await _login(api_client, steam_id=203)
    body = {**_VALID_FEEDBACK_BODY, "mode": "telepathy"}
    r = await api_client.post("/recommend/feedback", json=body, headers={"X-CSRF-Token": token})
    assert r.status_code == 422
    assert "mode" in r.json()["detail"]


async def test_feedback_rejects_when_both_game_ids_missing(
    api_client: AsyncClient,
) -> None:
    token = await _login(api_client, steam_id=204)
    body = {**_VALID_FEEDBACK_BODY}
    body.pop("app_id")
    r = await api_client.post("/recommend/feedback", json=body, headers={"X-CSRF-Token": token})
    assert r.status_code == 422


async def test_feedback_accepts_igdb_only_when_app_id_missing(
    api_client: AsyncClient,
) -> None:
    """Cross-platform candidates with no Steam app_id can still log feedback."""
    token = await _login(api_client, steam_id=205)
    body = {**_VALID_FEEDBACK_BODY}
    body.pop("app_id")
    body["igdb_game_id"] = 9999

    r = await api_client.post("/recommend/feedback", json=body, headers={"X-CSRF-Token": token})
    assert r.status_code == 200
    payload = r.json()
    assert payload["id"] == 1  # first row in the fixture's id counter

    rows = api_client.mock_session.added_rows  # type: ignore[attr-defined]
    assert len(rows) == 1
    row = rows[0]
    assert row.app_id is None
    assert row.igdb_game_id == 9999
    assert row.user_steam_id == 205


async def test_feedback_steam_id_comes_from_session_not_client(
    api_client: AsyncClient,
) -> None:
    """Even if the client tries to spoof user_steam_id, we use the session."""
    token = await _login(api_client, steam_id=76561198000000555)
    # Extra `user_steam_id` is ignored by the Pydantic model.
    body = {**_VALID_FEEDBACK_BODY, "user_steam_id": 99999}

    r = await api_client.post("/recommend/feedback", json=body, headers={"X-CSRF-Token": token})
    assert r.status_code == 200

    rows = api_client.mock_session.added_rows  # type: ignore[attr-defined]
    assert rows[-1].user_steam_id == 76561198000000555


async def test_feedback_does_not_consume_quota(api_client: AsyncClient) -> None:
    """Feedback is free — submitting many doesn't exhaust the daily quota."""
    settings = get_settings()
    token = await _login(api_client, steam_id=76561198000000666)

    for _ in range(settings.free_tier_refresh_limit_per_day + 5):
        r = await api_client.post(
            "/recommend/feedback",
            json=_VALID_FEEDBACK_BODY,
            headers={"X-CSRF-Token": token},
        )
        assert r.status_code == 200


async def test_feedback_persists_all_provided_fields(api_client: AsyncClient) -> None:
    """Every spec field should land on the ORM row exactly as submitted."""
    token = await _login(api_client, steam_id=999)
    body = {
        **_VALID_FEEDBACK_BODY,
        "igdb_game_id": 555,
        "feedback_note": "loved the soundtrack",
        "rank": 3,
    }
    r = await api_client.post("/recommend/feedback", json=body, headers={"X-CSRF-Token": token})
    assert r.status_code == 200

    rows = api_client.mock_session.added_rows  # type: ignore[attr-defined]
    row = rows[-1]
    assert row.app_id == 730
    assert row.igdb_game_id == 555
    assert row.mode == "playstyle"
    assert row.rank == 3
    assert row.score == 0.85
    assert row.verdict == "BUY_OR_WISHLIST"
    assert row.shown_reason == "Matches your Strategy preference"
    assert row.user_action == "interested"
    assert row.feedback_note == "loved the soundtrack"


# ---------------------------------------------------------------------------
# feedback_reason — Taste Model v2 backend prep
# ---------------------------------------------------------------------------


async def test_feedback_reason_accepted_when_valid(api_client: AsyncClient) -> None:
    """Optional Taste Model v2 field; valid enum value lands on the row."""
    token = await _login(api_client, steam_id=701)
    body = {**_VALID_FEEDBACK_BODY, "feedback_reason": "wrong_subgenre"}
    r = await api_client.post("/recommend/feedback", json=body, headers={"X-CSRF-Token": token})
    assert r.status_code == 200
    rows = api_client.mock_session.added_rows  # type: ignore[attr-defined]
    assert rows[-1].feedback_reason == "wrong_subgenre"


async def test_feedback_reason_null_is_backward_compatible(
    api_client: AsyncClient,
) -> None:
    """Pre-v2 clients that don't send the field still succeed."""
    token = await _login(api_client, steam_id=702)
    # _VALID_FEEDBACK_BODY doesn't include feedback_reason — Pydantic default
    # is None, which is allowed by the DB CHECK and the route's enum guard.
    r = await api_client.post(
        "/recommend/feedback",
        json=_VALID_FEEDBACK_BODY,
        headers={"X-CSRF-Token": token},
    )
    assert r.status_code == 200
    rows = api_client.mock_session.added_rows  # type: ignore[attr-defined]
    assert rows[-1].feedback_reason is None


async def test_feedback_reason_rejects_unknown_value(api_client: AsyncClient) -> None:
    """A reason not in the enum produces a clear 422 — not a generic DB error."""
    token = await _login(api_client, steam_id=703)
    body = {**_VALID_FEEDBACK_BODY, "feedback_reason": "definitely_not_a_reason"}
    r = await api_client.post("/recommend/feedback", json=body, headers={"X-CSRF-Token": token})
    assert r.status_code == 422
    assert "feedback_reason" in r.json()["detail"]


async def test_feedback_reason_accepts_each_enum_value(api_client: AsyncClient) -> None:
    """Smoke-test every allowed value to catch typos in the enum set."""
    from hyperion.models.recommendation_feedback import FEEDBACK_REASONS

    token = await _login(api_client, steam_id=704)
    for reason in FEEDBACK_REASONS:
        body = {**_VALID_FEEDBACK_BODY, "feedback_reason": reason}
        r = await api_client.post("/recommend/feedback", json=body, headers={"X-CSRF-Token": token})
        assert r.status_code == 200, f"reason {reason!r} rejected: {r.text}"
