import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from pydantic import SecretStr
from structlog.testing import capture_logs

from hyperion.config import get_settings
from hyperion.xbox.client import (
    XboxClient,
    XboxError,
    earned_entries,
    merge_earned,
    normalize,
    page_token,
    quarantine_unlock_time,
)

OBSERVED = datetime(2026, 10, 19, 12, tzinfo=UTC)
XUID = "2533274800000101"
NOT_AFTER = (datetime.now(UTC) + timedelta(hours=8)).replace(microsecond=0)


@pytest.fixture(autouse=True)
def entra_app(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "xbox_client_id", SecretStr("entra-client-id"))
    monkeypatch.setattr(settings, "xbox_client_secret", SecretStr("entra-client-secret"))
    monkeypatch.setattr(
        settings, "xbox_redirect_uri", "http://localhost:8000/connections/xbox/callback"
    )


# --- Timestamp hygiene: impossible unlock times never reach session inference ---


def test_valid_unlock_time_is_normalised_to_utc_iso_with_microseconds():
    value, reason = quarantine_unlock_time("2016-05-10T20:19:47.1140000Z", OBSERVED)
    assert value == "2016-05-10T20:19:47.114000+00:00" and reason is None


def test_future_unlock_time_is_quarantined():
    value, reason = quarantine_unlock_time("2026-10-20T12:00:00Z", OBSERVED)
    assert value is None and reason == "future"


def test_unlock_time_before_xbox_live_launch_is_quarantined():
    value, reason = quarantine_unlock_time("2005-11-21T23:59:59Z", OBSERVED)
    assert value is None and reason == "before_xbox_live"
    assert quarantine_unlock_time("2005-11-22T00:00:00Z", OBSERVED) == (
        "2005-11-22T00:00:00+00:00",
        None,
    )


@pytest.mark.parametrize(
    "raw",
    ["1970-01-01T00:00:00Z", "0001-01-01T00:00:00Z", "1970-01-01T00:00:00.0000000+00:00"],
)
def test_epoch_zero_unlock_time_is_quarantined(raw):
    assert quarantine_unlock_time(raw, OBSERVED) == (None, "epoch_zero")


@pytest.mark.parametrize("raw", [None, "", "yesterday", 12345, "2016-13-45T00:00:00Z"])
def test_missing_or_unparseable_unlock_time_is_unknown_not_zero(raw):
    value, reason = quarantine_unlock_time(raw, OBSERVED)
    assert value is None
    assert reason == ("missing" if raw in (None, "") else "unparseable")


# --- Normalisation keeps provider evidence, never invents sessions or playtime ---


def test_title_history_keeps_identity_counts_and_quarantines_last_unlock():
    key, data = normalize(
        "title",
        {
            "titleId": 1234567890,
            "serviceConfigId": "00000000-0000-0000-0000-0000499607d2",
            "name": "Example",
            "platform": "XboxOne",
            "titleType": "DGame",
            "lastUnlock": "2026-10-20T12:00:00Z",
            "earnedAchievements": 12,
            "currentGamerscore": 250,
            "maxGamerscore": 1000,
            "unexpectedPrivateField": "not retained",
        },
        observed_at=OBSERVED,
    )
    assert key == "1234567890"
    assert data["title_id"] == "1234567890"
    assert data["service_config_id"] == "00000000-0000-0000-0000-0000499607d2"
    assert data["name"] == "Example" and data["platform"] == "XboxOne"
    assert data["earned_achievements"] == 12
    assert data["current_gamerscore"] == 250 and data["max_gamerscore"] == 1000
    assert data["last_unlock"] is None and data["last_unlock_quarantine"] == "future"
    assert "unexpectedPrivateField" not in data and "sessions" not in data
    assert "minutes_played" not in data


@pytest.mark.parametrize("title_id", [None, "", "abc", -1, "1" * 21, {"id": 1}])
def test_title_without_verified_numeric_id_is_malformed(title_id):
    with pytest.raises(XboxError, match="malformed_response"):
        normalize("title", {"titleId": title_id, "name": "X"}, observed_at=OBSERVED)


def test_legacy_xbox360_title_history_is_normalised_to_the_same_shape():
    # Contract version 1 (the only history that lists Xbox 360 titles) uses its own shape.
    key, data = normalize(
        "title",
        {
            "lastPlayed": "2015-10-10T08:52:36.6730000Z",
            "currentAchievements": 46,
            "currentGamerscore": 1000,
            "sequence": 6,
            "titleId": 1128466428,
            "titleType": 1,
            "platforms": [1],
            "name": "StreetFighter IV",
            "totalAchievements": 50,
            "totalGamerscore": 1360,
        },
        observed_at=OBSERVED,
    )
    assert key == "1128466428" and data["title_id"] == "1128466428"
    assert data["name"] == "StreetFighter IV"
    assert data["platform"] == "Xbox360" and data["title_type"] == "Game"
    assert data["service_config_id"] is None
    assert data["earned_achievements"] == 46 and data["total_achievements"] == 50
    assert data["current_gamerscore"] == 1000 and data["max_gamerscore"] == 1360
    # No per-title unlock time exists here; lastPlayed is kept apart because the service
    # stamps whole batches of titles with one identical moment, so it is not play evidence.
    assert data["last_unlock"] is None and data["last_unlock_quarantine"] == "missing"
    assert data["last_played"] == "2015-10-10T08:52:36.673000+00:00"
    assert data["legacy_title_type"] == 1 and data["legacy_platforms"] == [1]


@pytest.mark.parametrize(
    ("title_type", "expected"), [(1, "Game"), (3, "DGame"), (5, "App"), (9, None)]
)
def test_legacy_title_types_map_to_the_modern_vocabulary_or_stay_unknown(title_type, expected):
    _, data = normalize(
        "title",
        {"titleId": 1, "titleType": title_type, "platforms": [1], "name": "T"},
        observed_at=OBSERVED,
    )
    assert data["title_type"] == expected and data["legacy_title_type"] == title_type


def test_v2_achievement_keeps_progress_state_and_unlock_time():
    key, data = normalize(
        "achievement",
        {
            "id": "7",
            "serviceConfigId": "scid",
            "name": "Explore",
            "description": "Find all ruins",
            "lockedDescription": "???",
            "isSecret": False,
            "progressState": "Achieved",
            "progression": {"timeUnlocked": "2016-05-10T20:19:47.1140000Z"},
            "rewards": [{"name": None, "value": "10", "type": "Gamerscore", "valueType": "Int"}],
            "rarity": {"currentCategory": "Rare", "currentPercentage": 4.2},
        },
        "1234567890",
        observed_at=OBSERVED,
    )
    assert key == "1234567890:7"
    assert data["title_id"] == "1234567890" and data["achievement_id"] == "7"
    assert data["progress_state"] == "Achieved" and data["unlocked"] is True
    assert data["time_unlocked"] == "2016-05-10T20:19:47.114000+00:00"
    assert data["time_unlocked_quarantine"] is None
    assert data["gamerscore"] == 10
    assert data["description"] == "Find all ruins" and data["name"] == "Explore"
    assert data["rarity"] == {"category": "Rare", "percentage": 4.2}


def test_v2_achievement_with_impossible_unlock_time_is_flagged_not_dropped():
    _, data = normalize(
        "achievement",
        {
            "id": "7",
            "name": "Explore",
            "progressState": "Achieved",
            "progression": {"timeUnlocked": "0001-01-01T00:00:00Z"},
        },
        "1234567890",
        observed_at=OBSERVED,
    )
    assert data["unlocked"] is True
    assert data["time_unlocked"] is None and data["time_unlocked_quarantine"] == "epoch_zero"


def test_not_started_achievement_has_no_unlock_time():
    _, data = normalize(
        "achievement",
        {"id": "8", "name": "Later", "progressState": "NotStarted", "progression": {}},
        "1234567890",
        observed_at=OBSERVED,
    )
    assert data["unlocked"] is False
    assert data["time_unlocked"] is None and data["time_unlocked_quarantine"] == "missing"


def test_v1_xbox360_achievement_is_normalised_to_the_same_shape():
    key, data = normalize(
        "achievement",
        {
            "id": 42,
            "titleId": 1234567890,
            "name": "Legacy",
            "description": "Old",
            "unlocked": True,
            "unlockedOnline": True,
            "isSecret": True,
            "gamerscore": 25,
            "timeUnlocked": "2009-03-01T10:00:00Z",
            "rarity": {"currentCategory": "Common", "currentPercentage": 60},
        },
        "1234567890",
        observed_at=OBSERVED,
    )
    assert key == "1234567890:42"
    assert data["progress_state"] == "Achieved" and data["unlocked"] is True
    assert data["time_unlocked"] == "2009-03-01T10:00:00+00:00"
    assert data["gamerscore"] == 25 and data["is_secret"] is True


@pytest.mark.parametrize(
    "item",
    [
        {"id": None, "progressState": "Achieved"},
        {"id": "7", "progressState": "Achieved", "name": {"unexpected": "object"}},
        {"id": "7", "progressState": 7},
        {"id": "7", "progressState": "Achieved", "rewards": "not-a-list"},
        {"id": "7", "progressState": "Achieved", "description": "a" * 4001},
    ],
)
def test_invalid_achievement_fields_are_malformed(item):
    with pytest.raises(XboxError, match="malformed_response"):
        normalize("achievement", item, "1234567890", observed_at=OBSERVED)


def test_achievement_requires_a_title_namespace():
    with pytest.raises(XboxError, match="malformed_response"):
        normalize("achievement", {"id": "7", "progressState": "Achieved"}, "", observed_at=OBSERVED)


# --- Pagination guards ---


def test_continuation_tokens_are_bounded_and_terminal_when_absent():
    assert page_token({"pagingInfo": {"continuationToken": "abc", "totalRecords": 3}}, "") == "abc"
    assert page_token({"pagingInfo": {"continuationToken": None, "totalRecords": 3}}, "abc") is None
    assert page_token({"pagingInfo": {}}, "") is None
    assert page_token({}, "") is None
    with pytest.raises(XboxError, match="malformed_response"):
        page_token({"pagingInfo": {"continuationToken": "abc"}}, "abc")
    with pytest.raises(XboxError, match="malformed_response"):
        page_token({"pagingInfo": {"continuationToken": 7}}, "")
    with pytest.raises(XboxError, match="malformed_response"):
        page_token({"pagingInfo": {"continuationToken": "x" * 4097}}, "")
    with pytest.raises(XboxError, match="malformed_response"):
        page_token({"pagingInfo": {"totalRecords": -1}}, "")


# --- OAuth exchange: secrets only go to Microsoft, nothing private is logged ---


def exchange_handler(requests, *, xsts_status=200, xsts_body=None):
    def handler(request):
        requests.append(request)
        if request.url.host == "login.live.com":
            body = request.content.decode()
            assert "client_secret=entra-client-secret" in body
            assert request.headers.get("authorization") is None
            return httpx.Response(
                200,
                json={
                    "access_token": "ms-access",
                    "refresh_token": "ms-refresh",
                    "expires_in": 3600,
                    "token_type": "bearer",
                    "user_id": "private-user-id",
                },
            )
        assert "entra-client-secret" not in request.content.decode()
        if request.url.host == "user.auth.xboxlive.com":
            assert request.headers["x-xbl-contract-version"] == "1"
            payload = json.loads(request.read())
            assert payload["Properties"]["RpsTicket"] == "d=ms-access"
            return httpx.Response(
                200,
                json={
                    "Token": "user-token",
                    "NotAfter": "2026-10-20T12:00:00.0000000Z",
                    "DisplayClaims": {"xui": [{"uhs": "user-hash"}]},
                },
            )
        if request.url.host == "xsts.auth.xboxlive.com":
            assert json.loads(request.read())["Properties"]["UserTokens"] == ["user-token"]
            return httpx.Response(
                xsts_status,
                json=xsts_body
                or {
                    "Token": "xsts-token",
                    "NotAfter": NOT_AFTER.strftime("%Y-%m-%dT%H:%M:%S.0000000Z"),
                    "DisplayClaims": {"xui": [{"uhs": "user-hash", "xid": XUID, "gtg": "Gamer"}]},
                },
            )
        raise AssertionError("unexpected host " + request.url.host)

    return handler


async def test_authorize_url_targets_microsoft_with_registered_app_and_state():
    async with httpx.AsyncClient() as http:
        url = httpx.URL(XboxClient(http).authorize_url("signed-state"))
    assert url.host == "login.live.com" and url.path == "/oauth20_authorize.srf"
    params = dict(url.params)
    assert params["client_id"] == "entra-client-id"
    assert params["scope"] == "XboxLive.signin XboxLive.offline_access"
    assert params["response_type"] == "code" and params["state"] == "signed-state"
    assert params["redirect_uri"] == "http://localhost:8000/connections/xbox/callback"
    assert "entra-client-secret" not in str(url)


async def test_exchange_derives_xsts_identity_and_stores_only_renewable_material():
    requests = []
    async with httpx.AsyncClient(transport=httpx.MockTransport(exchange_handler(requests))) as http:
        tokens, identity = await XboxClient(http).exchange("auth-code")
    assert [r.url.host for r in requests] == [
        "login.live.com",
        "user.auth.xboxlive.com",
        "xsts.auth.xboxlive.com",
    ]
    assert identity == {"account_id": XUID, "online_id": "Gamer"}
    assert tokens["access_token"] == "XBL3.0 x=user-hash;xsts-token"
    assert tokens["refresh_token"] == "ms-refresh"
    assert tokens["expires_at"] == NOT_AFTER.isoformat()
    assert "auth-code" not in str(tokens) and "ms-access" not in str(tokens)
    assert set(tokens) == {"access_token", "refresh_token", "expires_at", "refresh_expires_at"}


async def test_refresh_rotates_microsoft_refresh_token_and_rederives_xsts():
    requests = []
    async with httpx.AsyncClient(transport=httpx.MockTransport(exchange_handler(requests))) as http:
        tokens = await XboxClient(http).refresh("old-refresh")
    assert "grant_type=refresh_token" in requests[0].content.decode()
    assert "refresh_token=old-refresh" in requests[0].content.decode()
    assert tokens["refresh_token"] == "ms-refresh"
    assert tokens["access_token"] == "XBL3.0 x=user-hash;xsts-token"


async def test_exchange_without_app_registration_is_connector_not_configured(monkeypatch):
    monkeypatch.setattr(get_settings(), "xbox_client_id", SecretStr(""))
    async with httpx.AsyncClient() as http:
        with pytest.raises(XboxError, match="connector_not_configured"):
            await XboxClient(http).exchange("auth-code")
        with pytest.raises(XboxError, match="connector_not_configured"):
            XboxClient(http).authorize_url("state")


@pytest.mark.parametrize(
    ("xerr", "code"),
    [
        (2148916233, "xbox_profile_required"),
        (2148916238, "xbox_adult_account_required"),
        (2148916227, "xbox_profile_unavailable"),
        (999, "reauth_required"),
    ],
)
async def test_xsts_denials_map_to_fixed_codes_without_echoing_claims(xerr, code):
    requests = []
    handler = exchange_handler(
        requests,
        xsts_status=401,
        xsts_body={"Identity": "0", "XErr": xerr, "Message": "private-message", "Redirect": "x"},
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(XboxError) as error:
            await XboxClient(http).exchange("auth-code")
    assert error.value.code == code
    assert "private-message" not in str(error.value)


async def test_connection_diagnostics_identify_stage_without_private_values():
    requests = []
    with capture_logs() as logs:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(exchange_handler(requests))
        ) as http:
            await XboxClient(http).exchange("auth-code")
    diagnostics = [entry for entry in logs if entry["event"] == "xbox.provider.response"]
    assert [entry["stage"] for entry in diagnostics] == ["exchange", "user_auth", "xsts"]
    assert diagnostics[-1]["http_status"] == 200 and diagnostics[-1]["response_kind"] == "object"
    dumped = str(logs)
    for secret in (
        "auth-code",
        "ms-access",
        "ms-refresh",
        "user-token",
        "xsts-token",
        "user-hash",
        "entra-client-secret",
        XUID,
        "Gamer",
        "private-user-id",
    ):
        assert secret not in dumped, secret


async def test_token_endpoint_rejection_never_echoes_provider_body():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda r: httpx.Response(
                400, json={"error": "invalid_grant", "error_description": "private"}
            )
        )
    ) as http:
        with pytest.raises(XboxError, match="reauth_required") as error:
            await XboxClient(http).exchange("auth-code")
    assert "private" not in str(error.value)


async def test_token_rejection_logs_allowlisted_oauth_error_and_aadsts_code_only():
    body = {
        "error": "invalid_client",
        "error_description": "AADSTS7000215: Invalid client secret private-detail. Trace ID: t1",
    }
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(401, json=body))
    ) as http:
        with capture_logs() as logs, pytest.raises(XboxError, match="reauth_required"):
            await XboxClient(http).exchange("auth-code")
    entries = [e for e in logs if e["event"] == "xbox.provider.response"]
    assert entries[0]["stage"] == "exchange"
    assert entries[0]["oauth_error"] == "invalid_client"
    assert entries[0]["aadsts_code"] == 7000215
    assert "private-detail" not in str(logs)


async def test_unknown_oauth_error_name_is_logged_as_other_never_verbatim():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda r: httpx.Response(400, json={"error": "private-error-name-with-user-data"})
        )
    ) as http:
        with capture_logs() as logs, pytest.raises(XboxError, match="reauth_required"):
            await XboxClient(http).exchange("auth-code")
    entry = [e for e in logs if e["event"] == "xbox.provider.response"][0]
    assert entry["oauth_error"] == "other"
    assert entry["aadsts_code"] is None
    assert "private-error-name" not in str(logs)


async def test_provider_error_body_is_not_exposed():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda r: httpx.Response(403, json={"error": "private-token-and-user-data"})
        )
    ) as http:
        with pytest.raises(XboxError, match="private_or_unavailable") as error:
            await XboxClient(http).titles("XBL3.0 x=h;t", XUID, None)
    assert "private-token" not in str(error.value)


async def test_data_requests_send_xbl3_authorization_and_contract_headers():
    seen = []

    def handler(request):
        seen.append(request)
        if request.url.host == "achievements.xboxlive.com" and "history" in request.url.path:
            return httpx.Response(
                200, json={"titles": [], "pagingInfo": {"continuationToken": None}}
            )
        if request.url.host == "achievements.xboxlive.com":
            return httpx.Response(200, json={"achievements": [], "pagingInfo": {}})
        if request.url.host == "userstats.xboxlive.com":
            return httpx.Response(200, json={"statlistscollection": []})
        raise AssertionError(request.url)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = XboxClient(http)
        await client.titles("XBL3.0 x=h;t", XUID, "next-page")
        await client.titles("XBL3.0 x=h;t", XUID, None, legacy=True)
        await client.achievements("XBL3.0 x=h;t", XUID, "123", legacy=False, continuation=None)
        await client.achievements("XBL3.0 x=h;t", XUID, "123", legacy=True, continuation=None)
        await client.stats("XBL3.0 x=h;t", XUID, ["scid-a", "scid-b"])
    titles, legacy_titles, modern, legacy, stats = seen
    assert titles.url.path == f"/users/xuid({XUID})/history/titles"
    assert dict(titles.url.params)["continuationToken"] == "next-page"
    assert titles.headers["authorization"] == "XBL3.0 x=h;t"
    assert titles.headers["x-xbl-contract-version"] == "2"
    # The Xbox 360 history is the same path read under contract version 1.
    assert legacy_titles.url.path == f"/users/xuid({XUID})/history/titles"
    assert legacy_titles.headers["x-xbl-contract-version"] == "1"
    assert modern.url.path == f"/users/xuid({XUID})/achievements"
    assert dict(modern.url.params)["titleId"] == "123"
    assert modern.headers["x-xbl-contract-version"] == "2"
    assert legacy.url.path == f"/users/xuid({XUID})/titleachievements"
    assert legacy.headers["x-xbl-contract-version"] == "1"
    assert stats.method == "POST" and stats.url.path == "/batch"
    assert stats.headers["x-xbl-contract-version"] == "2"
    body = stats.read().decode()
    assert '"MinutesPlayed"' in body and '"scid-a"' in body and XUID in body


@pytest.mark.parametrize("xuid", ["", "me", "../x", "1?x=2", "1" * 21])
async def test_data_requests_refuse_unverified_xuid(xuid):
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))
    ) as http:
        with pytest.raises(XboxError, match="malformed_response"):
            await XboxClient(http).titles("XBL3.0 x=h;t", xuid, None)


# --- Xbox 360 earned state: the definitions list never says what the player earned ---


async def test_legacy_earned_achievements_use_the_contract_1_user_endpoint():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"achievements": [], "pagingInfo": {}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        await XboxClient(http).earned_achievements("XBL3.0 x=h;t", XUID, "123", "page-2")
    request = seen[0]
    assert request.url.path == f"/users/xuid({XUID})/achievements"
    assert dict(request.url.params) == {
        "titleId": "123",
        "maxItems": "100",
        "continuationToken": "page-2",
    }
    assert request.headers["x-xbl-contract-version"] == "1"
    assert request.headers["authorization"] == "XBL3.0 x=h;t"


def test_earned_entries_map_earned_ids_to_their_raw_unlock_times():
    entries = earned_entries(
        [
            {"id": 7, "unlocked": True, "timeUnlocked": "2009-03-01T10:00:00Z"},
            {"id": "8", "unlocked": True, "timeUnlocked": None},
            {"id": 9, "unlocked": False, "timeUnlocked": "2009-03-02T10:00:00Z"},
        ]
    )
    # A "not unlocked" row is never counted; a missing time stays missing, never invented.
    assert entries == {"7": "2009-03-01T10:00:00Z", "8": None}


@pytest.mark.parametrize(
    "items",
    [
        "not-a-list",
        [{"id": None}],
        [{"id": "../x"}],
        [["not", "a", "dict"]],
        [{"id": 7, "unlocked": "yes"}],
        # Without the flag a row could be a bare definition: never count it as earned.
        [{"id": 7, "timeUnlocked": "2009-03-01T10:00:00Z"}],
    ],
)
def test_earned_entries_reject_malformed_rows(items):
    with pytest.raises(XboxError, match="malformed_response"):
        earned_entries(items)


def test_merge_earned_marks_only_earned_definitions_achieved_with_their_time():
    definitions = [
        {"id": 7, "name": "Old", "unlocked": False, "gamerscore": 25, "timeUnlocked": None},
        {"id": 8, "name": "Never", "unlocked": False, "gamerscore": 10},
        {"id": 9, "name": "Corrupt", "unlocked": False, "gamerscore": 5},
        {"id": 10, "name": "Epoch", "unlocked": False, "gamerscore": 5},
    ]
    earned = {
        "7": "2009-03-01T10:00:00Z",
        "9": "2099-01-01T00:00:00Z",
        "10": "0001-01-01T00:00:00Z",
    }
    rows = {
        key: data
        for key, data in (
            normalize("achievement", merge_earned(item, earned), "987654321", observed_at=OBSERVED)
            for item in definitions
        )
    }
    assert rows["987654321:7"]["progress_state"] == "Achieved"
    assert rows["987654321:7"]["time_unlocked"] == "2009-03-01T10:00:00+00:00"
    assert rows["987654321:8"]["progress_state"] == "NotStarted"
    assert rows["987654321:8"]["time_unlocked"] is None
    # Earned with an impossible time: the unlock counts, its timing is quarantined.
    assert rows["987654321:9"]["unlocked"] is True
    assert rows["987654321:9"]["time_unlocked_quarantine"] == "future"
    assert rows["987654321:10"]["unlocked"] is True
    assert rows["987654321:10"]["time_unlocked_quarantine"] == "epoch_zero"


def test_merge_earned_never_marks_a_definition_achieved_without_an_earned_entry():
    item = {"id": 7, "name": "Old", "unlocked": True, "timeUnlocked": "2009-03-01T10:00:00Z"}
    merged = merge_earned(item, {})
    assert merged["unlocked"] is False and merged["timeUnlocked"] is None
