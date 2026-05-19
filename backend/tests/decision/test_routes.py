"""Route-level tests for /recommend/decision-report + /recommend/feedback.

Mirrors `tests/security/test_recommend_skeleton.py` for security invariants
(SECURITY.md §4.4 + §4.7): auth, CSRF, session-only steam_id, quota.

Heavy collaborators are patched (`build_decision_report` for the report
route; the ORM session is mocked by the conftest's `api_client` fixture).
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from httpx import AsyncClient

from hyperion.auth import session as auth_session
from hyperion.config import get_settings
from hyperion.decision.schemas import (
    SECTION_LABELS,
    DecisionItem,
    DecisionSection,
)
from hyperion.decision.verdicts import Confidence, Verdict
from hyperion.security.csrf import mint_token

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
    attrs = await auth_session.create_session(steam_id=steam_id)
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


async def test_decision_report_happy_path_returns_session_steam_id(
    api_client: AsyncClient,
) -> None:
    token = await _login(api_client, steam_id=76561198000000111)
    with patch(
        "hyperion.routes.decision.build_decision_report", new_callable=AsyncMock
    ) as mock_build:
        mock_build.return_value = ([], [], [], "playstyle")
        r = await api_client.post(
            "/recommend/decision-report",
            json=_VALID_REPORT_BODY,
            headers={"X-CSRF-Token": token},
        )
    assert r.status_code == 200
    body = r.json()
    assert body["steam_id"] == 76561198000000111
    assert body["source_mode"] == "playstyle"


async def test_decision_report_ignores_client_supplied_steam_id(
    api_client: AsyncClient,
) -> None:
    """SECURITY.md §4.4: steam_id always comes from session, never query string."""
    token = await _login(api_client, steam_id=76561198000000222)
    with patch(
        "hyperion.routes.decision.build_decision_report", new_callable=AsyncMock
    ) as mock_build:
        mock_build.return_value = ([], [], [], "playstyle")
        r = await api_client.post(
            "/recommend/decision-report?steam_id=76561198000000000",
            json=_VALID_REPORT_BODY,
            headers={"X-CSRF-Token": token},
        )
    assert r.status_code == 200
    assert r.json()["steam_id"] == 76561198000000222


async def test_decision_report_consumes_daily_quota(api_client: AsyncClient) -> None:
    settings = get_settings()
    token = await _login(api_client, steam_id=76561198000000333)
    with patch(
        "hyperion.routes.decision.build_decision_report", new_callable=AsyncMock
    ) as mock_build:
        mock_build.return_value = ([], [], [], "playstyle")
        for _ in range(settings.free_tier_refresh_limit_per_day):
            r = await api_client.post(
                "/recommend/decision-report",
                json=_VALID_REPORT_BODY,
                headers={"X-CSRF-Token": token},
            )
            assert r.status_code == 200
        r = await api_client.post(
            "/recommend/decision-report",
            json=_VALID_REPORT_BODY,
            headers={"X-CSRF-Token": token},
        )
    assert r.status_code == 429
    assert "Retry-After" in r.headers


async def test_decision_report_response_shape_includes_required_fields(
    api_client: AsyncClient,
) -> None:
    """Pin the wire shape — every field the frontend will read should appear."""
    token = await _login(api_client, steam_id=76561198000000444)
    label, desc = SECTION_LABELS[Verdict.BUY_OR_WISHLIST]
    item = DecisionItem(
        app_id=730,
        igdb_game_id=222,
        name="Counter-Strike 2",
        cover_url="https://cdn/730.jpg",
        score=0.85,
        verdict=Verdict.BUY_OR_WISHLIST,
        confidence=Confidence.HIGH,
        why_this_fits="Matches your Strategy preference",
        risk=None,
        best_time_to_play="Sunday evenings (your peak)",
        evidence_tags=["Strategy"],
        source_mode="playstyle",
        rank=0,
    )
    section = DecisionSection(
        verdict=Verdict.BUY_OR_WISHLIST,
        label=label,
        description=desc,
        items=[item],
    )
    with patch(
        "hyperion.routes.decision.build_decision_report", new_callable=AsyncMock
    ) as mock_build:
        mock_build.return_value = ([section], [item], [], "playstyle")
        r = await api_client.post(
            "/recommend/decision-report",
            json=_VALID_REPORT_BODY,
            headers={"X-CSRF-Token": token},
        )

    assert r.status_code == 200
    body = r.json()
    assert "sections" in body and "items" in body and "notes" in body
    assert len(body["items"]) == 1
    out = body["items"][0]
    for key in (
        "app_id",
        "igdb_game_id",
        "name",
        "cover_url",
        "score",
        "verdict",
        "confidence",
        "why_this_fits",
        "risk",
        "best_time_to_play",
        "evidence_tags",
        "source_mode",
        "rank",
    ):
        assert key in out, f"missing key {key!r} in item payload"
    assert out["verdict"] == "BUY_OR_WISHLIST"
    assert out["confidence"] == "HIGH"
    assert out["source_mode"] == "playstyle"


async def test_decision_report_safe_degradation_passes_notes_through(
    api_client: AsyncClient,
) -> None:
    """When the service returns degradation notes, the route surfaces them."""
    token = await _login(api_client, steam_id=76561198000000777)
    with patch(
        "hyperion.routes.decision.build_decision_report", new_callable=AsyncMock
    ) as mock_build:
        mock_build.return_value = (
            [],
            [],
            ["Profile has no taste embedding yet — sync your Steam library."],
            "playstyle",
        )
        r = await api_client.post(
            "/recommend/decision-report",
            json=_VALID_REPORT_BODY,
            headers={"X-CSRF-Token": token},
        )
    assert r.status_code == 200
    assert any("taste embedding" in n for n in r.json()["notes"])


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
    r = await api_client.post(
        "/recommend/feedback", json=body, headers={"X-CSRF-Token": token}
    )
    assert r.status_code == 422
    assert "user_action" in r.json()["detail"]


async def test_feedback_rejects_invalid_mode(api_client: AsyncClient) -> None:
    token = await _login(api_client, steam_id=203)
    body = {**_VALID_FEEDBACK_BODY, "mode": "telepathy"}
    r = await api_client.post(
        "/recommend/feedback", json=body, headers={"X-CSRF-Token": token}
    )
    assert r.status_code == 422
    assert "mode" in r.json()["detail"]


async def test_feedback_rejects_when_both_game_ids_missing(
    api_client: AsyncClient,
) -> None:
    token = await _login(api_client, steam_id=204)
    body = {**_VALID_FEEDBACK_BODY}
    body.pop("app_id")
    r = await api_client.post(
        "/recommend/feedback", json=body, headers={"X-CSRF-Token": token}
    )
    assert r.status_code == 422


async def test_feedback_accepts_igdb_only_when_app_id_missing(
    api_client: AsyncClient,
) -> None:
    """Cross-platform candidates with no Steam app_id can still log feedback."""
    token = await _login(api_client, steam_id=205)
    body = {**_VALID_FEEDBACK_BODY}
    body.pop("app_id")
    body["igdb_game_id"] = 9999

    r = await api_client.post(
        "/recommend/feedback", json=body, headers={"X-CSRF-Token": token}
    )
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

    r = await api_client.post(
        "/recommend/feedback", json=body, headers={"X-CSRF-Token": token}
    )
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
    r = await api_client.post(
        "/recommend/feedback", json=body, headers={"X-CSRF-Token": token}
    )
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
    r = await api_client.post(
        "/recommend/feedback", json=body, headers={"X-CSRF-Token": token}
    )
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
    r = await api_client.post(
        "/recommend/feedback", json=body, headers={"X-CSRF-Token": token}
    )
    assert r.status_code == 422
    assert "feedback_reason" in r.json()["detail"]


async def test_feedback_reason_accepts_each_enum_value(api_client: AsyncClient) -> None:
    """Smoke-test every allowed value to catch typos in the enum set."""
    from hyperion.models.recommendation_feedback import FEEDBACK_REASONS

    token = await _login(api_client, steam_id=704)
    for reason in FEEDBACK_REASONS:
        body = {**_VALID_FEEDBACK_BODY, "feedback_reason": reason}
        r = await api_client.post(
            "/recommend/feedback", json=body, headers={"X-CSRF-Token": token}
        )
        assert r.status_code == 200, f"reason {reason!r} rejected: {r.text}"
