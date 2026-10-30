"""The sync worker's public metadata fetch: SteamSpy tags, else store genres, else nothing."""

import httpx
import pytest

from hyperion.ingestion.client import SteamApiClient
from hyperion.sync.budget import ProviderBudget
from tests.catalog.test_enrich_minimal import Providers, store_entry

APP = 1001


@pytest.fixture(autouse=True)
def no_shared_budget(monkeypatch):
    """Pacing is the shared Redis bucket's job; these tests only need it to admit."""

    async def admit(self):
        return None

    monkeypatch.setattr(ProviderBudget, "acquire", admit)


async def fetch(providers):
    async with SteamApiClient(_transport=providers.transport()) as client:
        return await client.get_catalog_tags(APP)


async def test_steamspy_tags_are_returned_without_asking_the_store():
    providers = Providers(spy={APP: {"Fighting": 9}}, store={APP: store_entry(genres=["Action"])})

    assert await fetch(providers) == {"Fighting": 9}
    assert providers.asked("store") == []


async def test_store_genres_and_play_modes_fill_in_when_steamspy_has_no_tags():
    providers = Providers(
        spy={APP: []},
        store={APP: store_entry(genres=["Action"], categories=["Single-player", "Steam Cloud"])},
    )

    assert await fetch(providers) == {"Action": 1, "Singleplayer": 1}
    assert providers.asked("steamspy") == [APP] and providers.asked("store") == [APP]


async def test_no_provider_metadata_anywhere_is_an_empty_answer_not_an_error():
    providers = Providers(spy={APP: []}, store={APP: store_entry(success=False)})

    assert await fetch(providers) == {}


async def test_a_steamspy_error_raises_without_falling_back_to_the_store():
    providers = Providers(spy={APP: 403}, store={APP: store_entry(genres=["Action"])})

    with pytest.raises(httpx.HTTPStatusError):
        await fetch(providers)
    assert providers.asked("store") == []
