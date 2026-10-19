"""Public-profile GOG adapter: real page shapes, timestamp hygiene, polite pacing, no leaks."""

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from structlog.testing import capture_logs

from hyperion.gog.client import (
    USERNAME,
    GogClient,
    GogError,
    extract_profiles_data,
    normalize,
    quarantine_unlock_time,
    stats_page,
)

FIXTURES = Path(__file__).parent / "fixtures"
OBSERVED = datetime(2026, 10, 19, 12, tzinfo=UTC)
USER_ID = "49273858123456"
USERNAME_FIXTURE = "example_player"
WITCHER = "1207658930"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


# --- Timestamp hygiene: impossible unlock times never reach session inference ---


def test_unix_seconds_unlock_time_is_normalised_to_utc_iso():
    assert quarantine_unlock_time(1727550845, OBSERVED) == ("2024-09-28T19:14:05+00:00", None)
    assert quarantine_unlock_time("1727550845", OBSERVED) == ("2024-09-28T19:14:05+00:00", None)


def test_iso_last_session_is_normalised_to_utc():
    value, reason = quarantine_unlock_time("2026-09-28T21:14:05+02:00", OBSERVED)
    assert value == "2026-09-28T19:14:05+00:00" and reason is None


def test_future_unlock_time_is_quarantined():
    assert quarantine_unlock_time(4102444800, OBSERVED) == (None, "future")
    assert quarantine_unlock_time("2026-10-19T12:10:00+00:00", OBSERVED) == (None, "future")
    # Five minutes of clock skew is tolerated.
    assert quarantine_unlock_time("2026-10-19T12:04:00+00:00", OBSERVED)[1] is None


def test_unlock_time_before_gog_launch_is_quarantined():
    assert quarantine_unlock_time("2008-08-31T23:59:59+00:00", OBSERVED) == (None, "before_gog")
    assert quarantine_unlock_time(1220227199, OBSERVED) == (None, "before_gog")
    assert quarantine_unlock_time("2008-09-01T00:00:00+00:00", OBSERVED) == (
        "2008-09-01T00:00:00+00:00",
        None,
    )


@pytest.mark.parametrize("raw", [0, "0", "1970-01-01T00:00:00Z", -5, 0.0])
def test_epoch_zero_unlock_time_is_quarantined(raw):
    assert quarantine_unlock_time(raw, OBSERVED) == (None, "epoch_zero")


@pytest.mark.parametrize("raw", [None, ""])
def test_missing_unlock_time_is_unknown_not_zero(raw):
    assert quarantine_unlock_time(raw, OBSERVED) == (None, "missing")


@pytest.mark.parametrize(
    "raw", ["yesterday", True, {"unix": 1}, [1727550845], "2016-13-45T00:00:00Z", 10**20, "x" * 80]
)
def test_unparseable_unlock_time_is_quarantined(raw):
    assert quarantine_unlock_time(raw, OBSERVED) == (None, "unparseable")


# --- Tolerant extraction of the JSON GOG embeds in its profile pages ---


def test_extractor_finds_the_named_assignment_among_other_profiles_data():
    html = fixture("game_achievements_page.html")
    achievements = extract_profiles_data(html, "achievements")
    assert isinstance(achievements, list) and len(achievements) == 3
    assert achievements[0]["achievement"]["achievement_key"] == "LIVING_LEGEND"
    # Strings containing "=" and ";" do not cut the JSON short.
    assert achievements[0]["achievement"]["description"] == 'Reach level 70 = "max"; keep going.'
    user = extract_profiles_data(html, "currentUser")
    assert user["userId"] == USER_ID


@pytest.mark.parametrize(
    "html",
    [
        "<html><body>no script here</body></html>",
        "<script>window.profilesData.achievements = ;</script>",
        '<script>window.profilesData.achievements = [{"achievement": </script>',
        "<script>window.profilesData.achievementsLater = []</script>",
        "",
    ],
)
def test_extractor_reports_changed_page_shape_as_malformed(html):
    with pytest.raises(GogError, match="malformed_response"):
        extract_profiles_data(html, "achievements")


def test_extractor_bounds_oversized_pages():
    with pytest.raises(GogError, match="malformed_response"):
        extract_profiles_data("x" * 8_000_001, "achievements")


# --- Normalisation keeps provider evidence, never invents sessions or playtime ---


def test_stats_page_items_and_page_count_from_saved_page():
    body = json.loads(fixture("games_stats_page.json"))
    items, pages = stats_page(body)
    assert len(items) == 3 and pages == 2
    assert stats_page({"_embedded": {"items": []}}) == ([], None)


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"_embedded": {}},
        {"_embedded": {"items": "nope"}},
        {"_embedded": {"items": []}, "pages": "2"},
        {"_embedded": {"items": []}, "pages": -1},
        [],
    ],
)
def test_stats_page_without_items_list_is_malformed(body):
    with pytest.raises(GogError, match="malformed_response"):
        stats_page(body)


def test_game_from_saved_stats_page_keeps_playtime_and_last_session():
    items, _ = stats_page(json.loads(fixture("games_stats_page.json")))
    key, data = normalize("game", items[0], USER_ID, observed_at=OBSERVED)
    assert key == WITCHER
    assert data == {
        "game_id": WITCHER,
        "title": "The Witcher 3: Wild Hunt",
        "url": "/game/the_witcher_3_wild_hunt",
        "achievement_support": True,
        "playtime_minutes": 6150,
        "last_session": "2026-09-28T19:14:05+00:00",
        "last_session_quarantine": None,
    }
    assert "image" not in data and "sessions" not in data


def test_game_without_playtime_is_unknown_never_zero():
    items, _ = stats_page(json.loads(fixture("games_stats_page.json")))
    _, no_playtime = normalize("game", items[1], USER_ID, observed_at=OBSERVED)
    assert no_playtime["playtime_minutes"] is None
    assert no_playtime["last_session"] == "2015-03-02T17:40:11+00:00"
    _, no_stats = normalize("game", items[2], USER_ID, observed_at=OBSERVED)
    assert no_stats["playtime_minutes"] is None
    assert no_stats["last_session"] is None and no_stats["last_session_quarantine"] == "missing"
    assert no_stats["achievement_support"] is False


def test_game_stats_for_another_user_are_not_claimed():
    item = {"game": {"id": "1", "title": "X"}, "stats": {"999": {"playtime": 50}}}
    _, data = normalize("game", item, USER_ID, observed_at=OBSERVED)
    assert data["playtime_minutes"] is None


@pytest.mark.parametrize(
    "item",
    [
        {"game": {"id": None, "title": "X"}, "stats": {}},
        {"game": {"id": "abc", "title": "X"}, "stats": {}},
        {"game": {"id": "1" * 21, "title": "X"}, "stats": {}},
        {"game": {"id": "1", "title": {"nested": 1}}, "stats": {}},
        {"game": {"id": "1", "title": "X"}, "stats": {USER_ID: {"playtime": -1}}},
        {"game": {"id": "1", "title": "X"}, "stats": {USER_ID: {"playtime": "lots"}}},
        {"game": {"id": "1", "title": "X"}, "stats": {USER_ID: {"playtime": True}}},
        {"game": "not-an-object", "stats": {}},
        "not-an-object",
    ],
)
def test_invalid_game_fields_are_malformed(item):
    with pytest.raises(GogError, match="malformed_response"):
        normalize("game", item, USER_ID, observed_at=OBSERVED)


def test_achievements_from_saved_game_page_keep_key_state_time_and_rarity():
    entries = extract_profiles_data(fixture("game_achievements_page.html"), "achievements")
    key, data = normalize("achievement", entries[0], USER_ID, WITCHER, observed_at=OBSERVED)
    assert key == f"{WITCHER}:LIVING_LEGEND"
    assert data == {
        "game_id": WITCHER,
        "achievement_key": "LIVING_LEGEND",
        "achievement_id": "128964301",
        "name": "Living Legend",
        "description": 'Reach level 70 = "max"; keep going.',
        "visible": True,
        "unlocked": True,
        "unlock_time": "2024-09-28T19:14:05+00:00",
        "unlock_time_quarantine": None,
        "rarity_percent": 12.3,
        "rarity_level": "common",
    }
    _, future = normalize("achievement", entries[1], USER_ID, WITCHER, observed_at=OBSERVED)
    assert future["unlocked"] is True
    assert future["unlock_time"] is None and future["unlock_time_quarantine"] == "future"
    _, locked = normalize("achievement", entries[2], USER_ID, WITCHER, observed_at=OBSERVED)
    assert locked["unlocked"] is False
    assert locked["unlock_time"] is None and locked["unlock_time_quarantine"] == "missing"


def test_achievement_key_falls_back_to_id_and_rarity_is_optional():
    entry = {
        "achievement": {"id": "77", "name": "Plain", "rarity": "unknown"},
        "stats": {USER_ID: {"isUnlocked": True, "unlockDate": 1727550845}},
    }
    key, data = normalize("achievement", entry, USER_ID, WITCHER, observed_at=OBSERVED)
    assert key == f"{WITCHER}:77" and data["achievement_key"] == "77"
    assert data["rarity_percent"] is None and data["rarity_level"] is None
    assert data["description"] is None


@pytest.mark.parametrize(
    "entry",
    [
        {"achievement": {"name": "no key"}, "stats": {USER_ID: {"isUnlocked": True}}},
        {"achievement": {"achievement_key": "a b"}, "stats": {USER_ID: {"isUnlocked": True}}},
        {"achievement": {"achievement_key": "K"}, "stats": {}},
        {"achievement": {"achievement_key": "K"}, "stats": {USER_ID: {"isUnlocked": "yes"}}},
        {"achievement": {"achievement_key": "K"}, "stats": {USER_ID: {}}},
        {"achievement": {"achievement_key": "K", "name": 7}, "stats": {USER_ID: {"isUnlocked": 1}}},
        {"achievement": "x", "stats": {USER_ID: {"isUnlocked": True}}},
        "x",
    ],
)
def test_invalid_achievement_entries_are_malformed(entry):
    with pytest.raises(GogError, match="malformed_response"):
        normalize("achievement", entry, USER_ID, WITCHER, observed_at=OBSERVED)


def test_achievement_requires_a_game_namespace():
    entry = {"achievement": {"achievement_key": "K"}, "stats": {USER_ID: {"isUnlocked": False}}}
    with pytest.raises(GogError, match="malformed_response"):
        normalize("achievement", entry, USER_ID, "", observed_at=OBSERVED)


def test_unknown_kind_is_malformed():
    with pytest.raises(GogError, match="malformed_response"):
        normalize("trophy", {}, USER_ID, observed_at=OBSERVED)


# --- Username validation: the only user input, and it becomes a URL path segment ---


@pytest.mark.parametrize("name", ["example_player", "Ab-c.9", "abc", "a" * 64])
def test_username_pattern_accepts_profile_slugs(name):
    assert USERNAME.fullmatch(name)


@pytest.mark.parametrize(
    "name", ["", "ab", "../etc", "a/b", "a b", "a?x=1", ".dot", "-dash", "a" * 65, "ユーザー"]
)
def test_username_pattern_rejects_path_tricks_and_oversize(name):
    assert USERNAME.fullmatch(name) is None


# --- HTTP: public endpoints only, fixed error codes, nothing private is logged ---


def public_profile_handler(requests, *, stats_status=200, profile_html=None):
    def handler(request):
        requests.append(request)
        assert request.url.host == "www.gog.com"
        assert request.headers.get("cookie") is None
        assert request.headers.get("authorization") is None
        if request.url.path == f"/u/{USERNAME_FIXTURE}":
            return httpx.Response(
                200,
                text=profile_html or fixture("profile_page.html"),
                headers={"set-cookie": "gog_lc=private-cookie-value; Path=/"},
            )
        if request.url.path == f"/u/{USERNAME_FIXTURE}/games/stats":
            if stats_status != 200:
                return httpx.Response(stats_status, text="<html>private-page-body</html>")
            return httpx.Response(200, text=fixture("games_stats_page.json"))
        if request.url.path == f"/u/{USERNAME_FIXTURE}/game/{WITCHER}":
            assert dict(request.url.params) == {
                "sort": "user_unlock_date",
                "sort_user_id": USER_ID,
            }
            return httpx.Response(200, text=fixture("game_achievements_page.html"))
        raise AssertionError("unexpected path " + request.url.path)

    return handler


async def test_profile_resolves_user_id_and_confirms_the_stats_page_is_public():
    requests = []
    transport = httpx.MockTransport(public_profile_handler(requests))
    async with httpx.AsyncClient(transport=transport) as http:
        identity = await GogClient(http, pace_seconds=0).profile(USERNAME_FIXTURE)
    assert identity == {"account_id": USER_ID, "online_id": "Example_Player"}
    assert [r.url.path for r in requests] == [
        f"/u/{USERNAME_FIXTURE}",
        f"/u/{USERNAME_FIXTURE}/games/stats",
    ]
    assert dict(requests[1].url.params) == {"page": "1"}
    assert "Hyperion" in requests[0].headers["user-agent"]


async def test_private_profile_is_a_fixed_code_without_a_user_id():
    private = '<html><body><div hook-test="isPrivate">This profile is private</div></body></html>'
    transport = httpx.MockTransport(public_profile_handler([], profile_html=private))
    async with httpx.AsyncClient(transport=transport) as http:
        with pytest.raises(GogError, match="private_profile"):
            await GogClient(http, pace_seconds=0).profile(USERNAME_FIXTURE)


async def test_profile_whose_stats_are_not_public_is_private_profile():
    transport = httpx.MockTransport(public_profile_handler([], stats_status=403))
    async with httpx.AsyncClient(transport=transport) as http:
        with pytest.raises(GogError, match="private_profile") as error:
            await GogClient(http, pace_seconds=0).profile(USERNAME_FIXTURE)
    assert "private-page-body" not in str(error.value)


async def test_profile_page_for_a_different_user_is_not_trusted():
    html = fixture("profile_page.html").replace(
        '"username":"Example_Player"', '"username":"viewer"'
    )
    transport = httpx.MockTransport(public_profile_handler([], profile_html=html))
    async with httpx.AsyncClient(transport=transport) as http:
        with pytest.raises(GogError, match="malformed_response"):
            await GogClient(http, pace_seconds=0).profile(USERNAME_FIXTURE)


async def test_unknown_username_is_profile_not_found():
    transport = httpx.MockTransport(lambda r: httpx.Response(404, text="<html>missing</html>"))
    async with httpx.AsyncClient(transport=transport) as http:
        with pytest.raises(GogError, match="profile_not_found"):
            await GogClient(http, pace_seconds=0).profile(USERNAME_FIXTURE)


@pytest.mark.parametrize("name", ["", "../admin", "a b", "x" * 65])
async def test_requests_refuse_unverified_usernames_before_any_network(name):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json={})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = GogClient(http, pace_seconds=0)
        with pytest.raises(GogError, match="malformed_response"):
            await client.profile(name)
        with pytest.raises(GogError, match="malformed_response"):
            await client.games(name, 1)
        with pytest.raises(GogError, match="malformed_response"):
            await client.achievements(name, WITCHER, USER_ID)
    assert calls == []


@pytest.mark.parametrize(("game_id", "user_id"), [("abc", USER_ID), (WITCHER, "me"), ("", "")])
async def test_achievement_requests_refuse_unverified_ids(game_id, user_id):
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, text=""))
    ) as http:
        with pytest.raises(GogError, match="malformed_response"):
            await GogClient(http, pace_seconds=0).achievements(USERNAME_FIXTURE, game_id, user_id)


async def test_games_and_achievements_fetch_the_documented_public_urls():
    requests = []
    transport = httpx.MockTransport(public_profile_handler(requests))
    async with httpx.AsyncClient(transport=transport) as http:
        client = GogClient(http, pace_seconds=0)
        body = await client.games(USERNAME_FIXTURE, 2)
        entries = await client.achievements(USERNAME_FIXTURE, WITCHER, USER_ID)
    assert dict(requests[0].url.params) == {"page": "2"}
    assert body["pages"] == 2 and len(body["_embedded"]["items"]) == 3
    assert [e["achievement"]["achievement_key"] for e in entries] == [
        "LIVING_LEGEND",
        "CLOCK_SKEW",
        "STILL_LOCKED",
    ]


@pytest.mark.parametrize(
    ("status", "code"),
    [(429, "provider_rate_limited"), (500, "provider_unavailable"), (503, "provider_unavailable")],
)
async def test_rate_limit_and_outages_map_to_retryable_codes(status, code):
    transport = httpx.MockTransport(
        lambda r: httpx.Response(status, text="<html>private-page-body</html>")
    )
    async with httpx.AsyncClient(transport=transport) as http:
        with pytest.raises(GogError) as error:
            await GogClient(http, pace_seconds=0).games(USERNAME_FIXTURE, 1)
    assert error.value.code == code and "private-page-body" not in str(error.value)


async def test_network_failure_is_provider_unavailable():
    def handler(request):
        raise httpx.ConnectError("boom")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(GogError, match="provider_unavailable"):
            await GogClient(http, pace_seconds=0).games(USERNAME_FIXTURE, 1)


async def test_stats_page_that_is_html_or_not_an_object_is_malformed():
    for text in ("<html>login</html>", "[]", '"str"'):
        transport = httpx.MockTransport(lambda r, t=text: httpx.Response(200, text=t))
        async with httpx.AsyncClient(transport=transport) as http:
            with pytest.raises(GogError, match="malformed_response"):
                await GogClient(http, pace_seconds=0).games(USERNAME_FIXTURE, 1)


async def test_changed_game_page_shape_is_malformed_for_that_game_only():
    transport = httpx.MockTransport(lambda r: httpx.Response(200, text="<html>new layout</html>"))
    async with httpx.AsyncClient(transport=transport) as http:
        with pytest.raises(GogError, match="malformed_response"):
            await GogClient(http, pace_seconds=0).achievements(USERNAME_FIXTURE, WITCHER, USER_ID)


async def test_requests_are_paced_one_at_a_time(monkeypatch):
    sleeps = []

    async def sleep(seconds):
        sleeps.append(seconds)

    requests = []
    transport = httpx.MockTransport(public_profile_handler(requests))
    async with httpx.AsyncClient(transport=transport) as http:
        client = GogClient(http, pace_seconds=5)
        monkeypatch.setattr(client, "_sleep", sleep)
        await client.games(USERNAME_FIXTURE, 1)
        await client.games(USERNAME_FIXTURE, 2)
    assert len(requests) == 2
    # No wait before the first request; the second waits out the remaining interval.
    assert sleeps == [] or (len(sleeps) == 1 and 0 < sleeps[0] <= 5)
    assert len(sleeps) == 1


async def test_diagnostics_never_include_page_bodies_cookies_or_identity():
    requests = []
    with capture_logs() as logs:
        transport = httpx.MockTransport(public_profile_handler(requests))
        async with httpx.AsyncClient(transport=transport) as http:
            client = GogClient(http, pace_seconds=0)
            await client.profile(USERNAME_FIXTURE)
            await client.achievements(USERNAME_FIXTURE, WITCHER, USER_ID)
    diagnostics = [entry for entry in logs if entry["event"] == "gog.provider.response"]
    assert [entry["stage"] for entry in diagnostics] == ["profile", "stats", "achievements"]
    assert diagnostics[0]["http_status"] == 200 and diagnostics[0]["response_kind"] == "html"
    assert diagnostics[1]["response_kind"] == "object"
    dumped = str(logs)
    for private in (
        "private-cookie-value",
        "gog_lc",
        USER_ID,
        "Example_Player",
        USERNAME_FIXTURE,
        "Witcher",
        "LIVING_LEGEND",
        "set-cookie",
    ):
        assert private not in dumped, private
