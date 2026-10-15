"""Unit tests for catalog schema parsing. No I/O."""

from hyperion.catalog.schemas import (
    SteamSpyApp,
    _parse_owners_min,
    parse_steamspy_page,
)

# ---------------------------------------------------------------------------
# _parse_owners_min
# ---------------------------------------------------------------------------


def test_parse_owners_min_standard():
    assert _parse_owners_min("50,000,000 .. 100,000,000") == 50_000_000


def test_parse_owners_min_small():
    assert _parse_owners_min("0 .. 20,000") == 0


def test_parse_owners_min_empty():
    assert _parse_owners_min("") == 0


def test_parse_owners_min_malformed():
    assert _parse_owners_min("unknown") == 0


# ---------------------------------------------------------------------------
# parse_steamspy_page
# ---------------------------------------------------------------------------


def _make_page(*apps: dict) -> dict:
    return {str(a["appid"]): {k: v for k, v in a.items() if k != "appid"} for a in apps}


def test_parse_steamspy_page_happy_path():
    raw = _make_page(
        {
            "appid": 730,
            "name": "Counter-Strike 2",
            "positive": 978432,
            "negative": 120000,
            "owners": "50,000,000 .. 100,000,000",
            "average_forever": 22000,
            "tags": {"Action": 2000, "Free to Play": 1500},
        }
    )
    apps = parse_steamspy_page(raw)
    assert len(apps) == 1
    app = apps[0]
    assert app.app_id == 730
    assert app.name == "Counter-Strike 2"
    assert app.positive == 978432
    assert app.negative == 120000
    assert app.owners_min == 50_000_000
    assert app.avg_playtime_forever == 22000
    assert app.tags == {"Action": 2000, "Free to Play": 1500}


def test_parse_steamspy_page_total_reviews():
    app = SteamSpyApp(
        app_id=1, name="X", positive=80, negative=20, owners_min=0, avg_playtime_forever=0
    )
    assert app.total_reviews == 100


def test_parse_steamspy_page_cover_url():
    app = SteamSpyApp(
        app_id=440, name="TF2", positive=0, negative=0, owners_min=0, avg_playtime_forever=0
    )
    assert app.cover_url == "https://cdn.akamai.steamstatic.com/steam/apps/440/header.jpg"


def test_parse_steamspy_page_missing_optional_fields():
    raw = {"123": {"name": "Minimal Game"}}
    apps = parse_steamspy_page(raw)
    assert len(apps) == 1
    assert apps[0].app_id == 123
    assert apps[0].positive == 0
    assert apps[0].tags is None


def test_parse_steamspy_page_skips_malformed_entries():
    raw: dict = {
        "not-a-number": {"name": "Bad key"},
        "456": {"name": "Good Game", "positive": 100, "negative": 10},
    }
    apps = parse_steamspy_page(raw)
    app_ids = [a.app_id for a in apps]
    assert 456 in app_ids
    assert all(a.app_id != 0 for a in apps)


def test_parse_steamspy_page_non_dict_value_skipped():
    raw: dict = {"789": "not a dict"}
    apps = parse_steamspy_page(raw)
    assert apps == []


def test_parse_steamspy_page_tags_zero_int_handled():
    # SteamSpy sometimes returns 0 for the tags field
    raw = {"100": {"name": "Game", "tags": 0}}
    apps = parse_steamspy_page(raw)
    assert apps[0].tags is None


def test_parse_steamspy_page_empty():
    assert parse_steamspy_page({}) == []
