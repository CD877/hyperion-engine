"""Synthetic favourites library on top of the guarded e2e harness. Disposable stacks only."""

from __future__ import annotations

import tests.e2e_workflows as w

HOSTILE = '<img src=x onerror="window.__q1_xss=1"> 星河 & Synthetic'
LONG = "The Unreasonably Long Chronicle of the Last Lighthouse Keeper and the Moon"

# id -> (title, tags, hours played)
GAMES = {
    10001: ("Hollow Lantern", {"Metroidvania": 100, "2D Platformer": 80, "Atmospheric": 60}, 210),
    10002: ("Ironwood Tactics", {"Turn-Based Tactics": 100, "Strategy": 80, "Tactical RPG": 50}, 96),
    10003: ("Starfall Drifters", {"Space": 100, "Roguelike": 80, "Sci-fi": 60}, 64),
    10004: ("Brine & Ember", {"Souls-like": 100, "Action RPG": 80, "Dark Fantasy": 60}, 58),
    10005: ("Kettle Kingdom", {"Cozy": 100, "Farming Sim": 80, "Relaxing": 60}, 45),
    10006: (LONG, {"Story Rich": 100, "Walking Simulator": 80, "Atmospheric": 60}, 33),
    10007: ("Paper Moons", {"Puzzle": 100, "Story Rich": 80, "Hand-drawn": 60}, 12),
    10008: ("Tidebound", {"JRPG": 100, "Turn-Based Combat": 80, "Anime": 60}, 120),
    10009: ("Tidebound: Definitive Edition", {"JRPG": 100, "Turn-Based Combat": 80, "Anime": 60}, 8),
    10010: ("Quiet Orchard", {"Cozy": 100, "Relaxing": 80, "Singleplayer": 60}, 2),
    10011: ("Salt Road", {"Survival": 100, "Open World": 80, "Crafting": 60}, 25),
    10012: ("Neon Parry", {"2D Fighter": 100, "Fighting": 90, "Competitive": 60}, 300),
    10013: ("Glasswing", {"Metroidvania": 100, "2D Platformer": 80, "Difficult": 60}, 18),
    10014: ("Cinder Court", {"Deckbuilding": 100, "Card Game": 80, "Roguelike Deckbuilder": 60}, 70),
    10015: ("Marrow Deep", {"Horror": 100, "Atmospheric": 80, "Singleplayer": 60}, 6),
    10016: ("Sunken Choir", {"Story Rich": 100, "Atmospheric": 80, "Music": 60}, 5),
    10017: ("Rally Fields", {"Racing": 100, "Arcade": 80, "Driving": 60}, 0),
    10018: (HOSTILE, {"Puzzle": 100, "Comedy": 80, "Singleplayer": 60}, 22),
}
# Catalog rows nobody owns, for search and for adding a game from outside the library.
EXTRA = {
    10019: ("Hollow Lantern 2", {"Metroidvania": 100, "2D Platformer": 80, "Atmospheric": 60}),
    10020: ("Harbor Lights", {"Story Rich": 100, "Adventure": 80, "Atmospheric": 60}),
    10021: ("Lantern Festival", {"Cozy": 100, "Casual": 80, "Relaxing": 60}),
    10022: ("Moonlit Tactics", {"Turn-Based Tactics": 100, "Strategy": 80}),
    10023: ("Skyward Blades", {"2D Fighter": 100, "Fighting": 90}),
    10024: ("Tidebound II", {"JRPG": 100, "Turn-Based Combat": 80, "Anime": 60}),
    10025: ("Cartographer", {"Exploration": 100, "Puzzle": 80}),
}


def title(app_id):
    if app_id in GAMES:
        return GAMES[app_id][0]
    if app_id in EXTRA:
        return EXTRA[app_id][0]
    return f"Synthetic game {app_id}"


def tags(app_id):
    if app_id in GAMES:
        return GAMES[app_id][1]
    if app_id in EXTRA:
        return EXTRA[app_id][1]
    return {"Adventure": 100, "Singleplayer": 50}


async def get_owned_games(self, steam_id):
    from hyperion.ingestion.errors import ProviderBlocked
    from hyperion.ingestion.parsers import parse_owned_games

    if self.state.scenario in {"blocked", "no_catalog"}:
        raise ProviderBlocked("private_or_unavailable")
    games = (
        []
        if self.state.scenario == "empty"
        else [
            {"appid": app_id, "name": title(app_id), "playtime_forever": hours * 60}
            for app_id, (_, _, hours) in GAMES.items()
        ]
    )
    return parse_owned_games({"response": {"game_count": len(games), "games": games}}, steam_id)


w.APP_IDS = tuple(GAMES)
w.WorkflowState.title = staticmethod(title)
w.WorkflowState.tags = staticmethod(tags)
w.FixtureProvider.get_owned_games = get_owned_games


def create_test_app():
    from tests.e2e_provider_app import create_test_app as factory

    return factory()
