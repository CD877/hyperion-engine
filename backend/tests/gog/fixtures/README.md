# GOG page fixtures

Shapes follow the public-profile contract verified on 2026-10-19 from Playnite's MIT
connectors (`CommonPluginsStores/Gog/GogApi.cs` and its `Models/ProfileGames.cs`,
`Models/Achievements.cs`, `Models/ProfileUser.cs`; see
`docs/superpowers/reviews/2026-10-19-playnite-donor-dissection.md`):

- `games_stats_page.json`: `GET https://www.gog.com/u/{username}/games/stats?page=1`
  (`page`, `limit`, `pages`, `total`, `_links`, `_embedded.items[].game`,
  `_embedded.items[].stats.{userId}.{playtime,lastSession}`; GOG returns an empty
  array for a game with no stats).
- `game_achievements_page.html`: `GET https://www.gog.com/u/{username}/game/{gameId}?sort=user_unlock_date&sort_user_id={userId}`
  with `window.profilesData.achievements = [...]` embedded in a script tag
  (`achievement.{id,achievement_id,achievement_key,visible,name,description,rarity,...}`
  and `stats.{userId}.{isUnlocked,unlockDate}` in unix seconds).
- `profile_page.html`: `GET https://www.gog.com/u/{username}` with
  `window.profilesData.currentUser = {...}` (`userId`, `username`, `stats`).

These files are reconstructions from those documented shapes with synthetic values, not
saved copies of a live profile. Replace them with saved pages from the owner's public
profile (username supplied by the owner) once available, keeping the synthetic user id
and names so the assertions in `tests/gog/test_client.py` still hold.
