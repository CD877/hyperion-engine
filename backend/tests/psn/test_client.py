import httpx
import pytest
from structlog.testing import capture_logs

from hyperion.psn.client import PsnClient, PsnError, normalize, page_offset


def test_game_history_preserves_reported_evidence_without_inventing_sessions():
    key, data = normalize(
        "game",
        {
            "titleId": "PPSA12345_00",
            "name": "Example",
            "category": "ps5_native_game",
            "playDuration": "PT228H56M33S",
            "playCount": 23,
            "firstPlayedDateTime": "2024-01-01T12:00:00Z",
            "lastPlayedDateTime": "2026-10-18T12:00:00Z",
            "concept": {"id": 10009763, "titleIds": ["PPSA12345_00"]},
            "unexpectedPrivateField": "not retained",
        },
    )
    assert key == "PPSA12345_00"
    assert data["playtime_seconds"] == 824193
    assert data["playCount"] == 23
    assert data["concept"]["id"] == "10009763"
    assert "sessions" not in data and "unexpectedPrivateField" not in data


@pytest.mark.parametrize("duration", [None, "", "PT", "forever", "P1M", "-PT1H"])
def test_unknown_duration_is_not_zero(duration):
    _, data = normalize("game", {"titleId": "A", "playDuration": duration})
    assert data["playtime_seconds"] is None


def test_trophy_definitions_keep_grade_group_rarity_and_description():
    key, data = normalize(
        "definition",
        {
            "trophyId": 7,
            "trophyType": "gold",
            "trophyGroupId": "002",
            "trophyName": "Explore",
            "trophyDetail": "Find all ruins",
            "trophyEarnedRate": "1.2",
            "trophyHidden": True,
        },
        "trophy2:NPWR12345_00",
    )
    assert key == "trophy2:NPWR12345_00:7"
    assert data["trophyType"] == "gold" and data["trophyGroupId"] == "002"
    assert data["trophyDetail"] == "Find all ruins"


@pytest.mark.parametrize("progress", ["0", "100", "12.5", 0, 100])
def test_trophy_unlocks_preserve_provider_progress_representation(progress):
    key, data = normalize(
        "earning",
        {"trophyId": 7, "earned": True, "progress": progress},
        "trophy:NPWR12345_00",
    )
    assert key == "trophy:NPWR12345_00:7"
    assert data["earned"] is True and data["progress"] == progress


@pytest.mark.parametrize("progress", [{"value": 1}, True, -1, "a" * 4001])
def test_trophy_unlocks_reject_invalid_progress(progress):
    with pytest.raises(PsnError, match="malformed_response"):
        normalize("earning", {"trophyId": 7, "progress": progress}, "trophy:NPWR12345_00")


def test_title_summary_progress_still_requires_a_number():
    with pytest.raises(PsnError, match="malformed_response"):
        normalize("title", {"npCommunicationId": "NPWR12345_00", "progress": "100"})


def test_pagination_detects_missing_and_repeated_pages():
    assert page_offset({"totalItemCount": 3, "nextOffset": 2}, 0, 2) == 2
    assert page_offset({"totalItemCount": 3}, 2, 1) is None
    with pytest.raises(PsnError, match="malformed_response"):
        page_offset({"totalItemCount": 3, "nextOffset": 0}, 0, 2)
    with pytest.raises(PsnError, match="malformed_response"):
        page_offset({"totalItemCount": 3}, 0, 0)


@pytest.mark.parametrize("next_offset", [1, 5])
def test_page_offsets_cannot_overlap_or_skip_items(next_offset):
    with pytest.raises(PsnError, match="malformed_response"):
        page_offset({"totalItemCount": 5, "nextOffset": next_offset}, 0, 2)


def test_null_optional_concept_titles_do_not_break_normalization():
    _, data = normalize("game", {"titleId": "A", "concept": {"id": 1, "titleIds": None}})
    assert data["concept"]["titleIds"] == []


def test_invalid_optional_name_does_not_reach_the_ui():
    with pytest.raises(PsnError, match="malformed_response"):
        normalize("game", {"titleId": "A", "name": {"unexpected": "object"}})


async def test_auth_exchange_sends_cookie_only_to_sony_and_drops_npsso():
    requests = []

    def handler(request):
        requests.append(request)
        if request.url.path.endswith("authorize"):
            assert request.headers["cookie"] == "npsso=" + "a" * 64
            return httpx.Response(
                302,
                headers={"location": "com.scee.psxandroid.scecompcall://redirect?code=safe-code"},
            )
        assert "cookie" not in request.headers
        return httpx.Response(
            200,
            json={
                "access_token": "access",
                "refresh_token": "refresh",
                "expires_in": 3600,
                "refresh_token_expires_in": 86400,
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        result = await PsnClient(http).authenticate("a" * 64)
    assert result["refresh_token"] == "refresh"
    assert "npsso" not in result
    assert len(requests) == 2


async def test_auth_rejects_unexpected_redirect_and_never_echoes_secret():
    secret = "a" * 64
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda r: httpx.Response(302, headers={"location": "https://evil.test/?code=" + secret})
        )
    ) as http:
        with pytest.raises(PsnError) as error:
            await PsnClient(http).authenticate(secret)
        assert secret not in str(error.value)
        assert str(error.value) == "reauth_required"


async def test_provider_error_body_is_not_exposed():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda r: httpx.Response(403, json={"error": "private-token-and-user-data"})
        )
    ) as http:
        with pytest.raises(PsnError, match="private_or_unavailable") as error:
            await PsnClient(http).get("token", "/gamelist/v2/users/me/titles")
        assert "private-token" not in str(error.value)


async def test_connection_diagnostics_identify_failing_stage_without_private_values():
    private = "sensitive-response-value"

    def handler(request):
        if request.url.path.endswith("authorize"):
            return httpx.Response(
                302,
                headers={"location": "com.scee.psxandroid.scecompcall://redirect?code=" + private},
            )
        if request.url.path.endswith("token"):
            return httpx.Response(
                200,
                json={
                    "access_token": private,
                    "refresh_token": private,
                    "expires_in": 3600,
                    "refresh_token_expires_in": 86400,
                },
            )
        if request.url.path.endswith("trophySummary"):
            return httpx.Response(200, json={"accountId": "1234567890123456789"})
        return httpx.Response(200, json={"error": {"code": 123, "message": private}})

    with capture_logs() as logs:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            client = PsnClient(http)
            tokens = await client.authenticate("a" * 64)
            with pytest.raises(PsnError, match="malformed_response"):
                await client.identity(tokens["access_token"])
    diagnostics = [entry for entry in logs if entry["event"] == "psn.provider.response"]
    assert [entry["stage"] for entry in diagnostics] == [
        "authorize",
        "exchange",
        "trophy_summary",
        "profile",
    ]
    assert diagnostics[-1]["http_status"] == 200
    assert diagnostics[-1]["response_kind"] == "object"
    assert diagnostics[-1]["provider_error_code"] == 123
    assert private not in str(logs) and "a" * 64 not in str(logs)
    assert "Cookie" not in str(logs) and "Bearer" not in str(logs)
    assert "1234567890123456789" not in str(logs)


async def test_identity_uses_verified_numeric_account_id_for_profile_lookup():
    def handler(request):
        assert request.headers["authorization"] == "Bearer account-access"
        if request.url.path == "/api/trophy/v1/users/me/trophySummary":
            return httpx.Response(200, json={"accountId": "1234567890123456789"})
        if request.url.path == "/api/userProfile/v1/internal/users/1234567890123456789/profiles":
            return httpx.Response(200, json={"onlineId": "ExamplePlayer"})
        # Sony rejects the unsupported 'me' alias on this profile endpoint.
        return httpx.Response(400, json={"error": {"code": 2281473}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        identity = await PsnClient(http).identity("account-access")
    assert identity == {"account_id": "1234567890123456789", "online_id": "ExamplePlayer"}


@pytest.mark.parametrize("account_id", [None, "me", "../other", "1?query=other", "1" * 21])
async def test_identity_rejects_unverified_account_id_before_profile_request(account_id):
    def handler(request):
        assert request.url.path == "/api/trophy/v1/users/me/trophySummary"
        return httpx.Response(200, json={"accountId": account_id})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(PsnError, match="malformed_response"):
            await PsnClient(http).identity("account-access")


async def test_non_json_diagnostics_never_record_provider_html_or_headers():
    with capture_logs() as logs:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda r: httpx.Response(
                    200, text="<html>private-detail</html>", headers={"set-cookie": "secret"}
                )
            )
        ) as http:
            with pytest.raises(PsnError, match="malformed_response"):
                await PsnClient(http).identity("private-credential")
    assert logs[-1]["response_kind"] == "non_json"
    assert "private" not in str(logs) and "secret" not in str(logs)
