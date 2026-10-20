"""Gamertag lookup: Hyperion's reader token resolves a public profile to a verified XUID."""

import httpx
import pytest

from hyperion.xbox.client import GAMERTAG, XboxClient, XboxError

READER = "XBL3.0 x=reader-hash;reader-xsts"


def profile_handler(seen, *, status=200, body=None):
    def handler(request):
        seen.append(request)
        if body is not None or status != 200:
            return httpx.Response(status, json=body or {})
        return httpx.Response(
            200,
            json={
                "profileUsers": [
                    {
                        "id": "2533274800000101",
                        "hostId": "2533274800000101",
                        "settings": [{"id": "Gamertag", "value": "Gamer"}],
                        "isSparseProfile": False,
                    }
                ]
            },
        )

    return handler


@pytest.mark.parametrize("tag", ["Gamer", "Major Nelson", "Gamer#1234", "a1 b2#9"])
def test_gamertag_pattern_accepts_classic_and_suffixed_tags(tag):
    assert GAMERTAG.fullmatch(tag)


@pytest.mark.parametrize(
    "tag", ["", " ", "a" * 16, "bad/slash", "../x", "tag#12345", "tag#", "x?y=1"]
)
def test_gamertag_pattern_rejects_paths_and_overlong_input(tag):
    assert GAMERTAG.fullmatch(tag) is None


async def test_lookup_uses_the_profile_endpoint_with_the_reader_token():
    seen = []
    async with httpx.AsyncClient(transport=httpx.MockTransport(profile_handler(seen))) as http:
        identity = await XboxClient(http).gamertag(READER, "Major Nelson#42")
    assert identity == {"account_id": "2533274800000101", "online_id": "Gamer"}
    request = seen[0]
    assert request.url.host == "profile.xboxlive.com"
    assert request.url.raw_path.decode().startswith(
        "/users/gt(Major%20Nelson%2342)/profile/settings"
    )
    assert dict(request.url.params)["settings"] == "Gamertag"
    assert request.headers["authorization"] == READER
    assert request.headers["x-xbl-contract-version"] == "2"


async def test_unknown_gamertag_is_a_fixed_code_without_echoing_the_body():
    seen = []
    handler = profile_handler(seen, status=404, body={"description": "private-detail"})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(XboxError, match="gamertag_not_found") as error:
            await XboxClient(http).gamertag(READER, "Nobody")
    assert "private-detail" not in str(error.value)


async def test_private_profile_is_private_or_unavailable():
    seen = []
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(profile_handler(seen, status=403))
    ) as http:
        with pytest.raises(XboxError, match="private_or_unavailable"):
            await XboxClient(http).gamertag(READER, "Hidden")


@pytest.mark.parametrize(
    "body",
    [
        {"profileUsers": []},
        {"profileUsers": [{"id": "me", "settings": []}]},
        {
            "profileUsers": [
                {"id": "2533274800000101", "settings": [{"id": "Gamertag", "value": ""}]}
            ]
        },
        {
            "profileUsers": [
                {"id": "2533274800000101", "settings": [{"id": "Gamertag", "value": "x" * 200}]}
            ]
        },
        {"profileUsers": "not-a-list"},
    ],
)
async def test_malformed_profile_bodies_never_yield_an_identity(body):
    seen = []
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(profile_handler(seen, body=body))
    ) as http:
        with pytest.raises(XboxError, match="malformed_response"):
            await XboxClient(http).gamertag(READER, "Gamer")


@pytest.mark.parametrize("tag", ["", "a" * 16, "bad/slash", "tag#12345"])
async def test_invalid_gamertag_never_reaches_the_network(tag):
    seen = []
    async with httpx.AsyncClient(transport=httpx.MockTransport(profile_handler(seen))) as http:
        with pytest.raises(XboxError, match="invalid_gamertag"):
            await XboxClient(http).gamertag(READER, tag)
    assert seen == []
