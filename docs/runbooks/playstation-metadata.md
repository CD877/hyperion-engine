# Public PlayStation metadata

The curated registry in `backend/src/hyperion/profile/playstation_metadata.py` enriches 26 public game identities without requiring a Steam catalog match. Sources were reviewed on 2026-10-19. No account history, provider identifier, playtime, ownership, price or access claim is stored here. Runtime lookup is local and does not call any external service.

## Contract and matching

The module exports frozen `PlaystationMetadata(name, tags, source_urls, description='')`, `lookup_playstation_metadata(name)` and `is_known_playstation_game(name)`. An unknown title returns `None`/`False`; callers must retain unknown history separately and report its missing metadata honestly.

Lookup removes trademark symbols before Unicode NFKC normalization, case folds, and ignores punctuation/whitespace. It uses exact normalized keys and a short explicit alias list. It does not apply edit distance, substring matching, franchise expansion or global edition/platform suffix removal. Numbered sequels, DLC, remakes and individual members of collections do not inherit another entry's tags. For example, Persona 5 Royal, The Last of Us Part I, Until Dawn (2024), Uncharted: Drake's Fortune, Guilty Gear Xrd REV 2 and Demon's Souls (PS3) remain unknown.

A name-only API cannot disambiguate two releases that have exactly the same bare title. The sources selected for Until Dawn, Shadow of the Colossus and Demon's Souls describe the requested PS4 original, PS4 remake and PS5 remake respectively. Their bare-name entries deliberately describe shared premise/mechanics and do not claim a specific release year or console. The calling history source must preserve its provider identity and platform; this registry is not a license, edition or cross-platform deduplication authority. Explicit platform aliases are accepted only where listed. Grand Theft Auto V (PlayStation 5) retains its platform qualifier.

## Source basis

Tags translate the sources' genre labels or explicit mechanics into existing catalog vocabulary: role-playing becomes `RPG`, 2D fighting becomes `2D Fighter`, and a described consequential branching narrative supports `Choices Matter`. This is a small curated vocabulary mapping, not a claim that publishers supply Steam tags. Descriptions are short factual paraphrases. No difficulty, completion/session length, comfort, personal preference or current multiplayer availability is inferred.

| Identity | Tags | Primary evidence |
| --- | --- | --- |
| Bloodborne | Action RPG, RPG, Souls-like, Horror | [PlayStation product page](https://www.playstation.com/en-us/games/bloodborne/) explicitly describes an action RPG and horror setting; [Sony editorial](https://blog.playstation.com/2018/10/25/playstation-now-6-classic-horror-games-to-download-for-ps4/) explicitly calls it a Soulslike. |
| The Last of Us Remastered | Action, Adventure | [PS4 product page](https://www.playstation.com/en-us/games/the-last-of-us-remastered/) identifies the remaster, genres and Joel/Ellie premise. |
| Until Dawn | Adventure, Horror, Choices Matter | [2015 PS4 listing](https://store.playstation.com/en-us/product/UP9000-CUSA00359_00-UNTILDAWN0000001/) labels horror/adventure and describes decisions determining survival. |
| Uncharted: The Nathan Drake Collection | Action, Adventure | [Official series overview](https://www.playstation.com/en-us/uncharted/) identifies action adventure and the three included single-player campaigns. It does not turn the collection into three played titles. |
| FIFA 15 | Sports, Football (Soccer) | [EA launch announcement](https://news.ea.com/press-releases/press-releases-details/2014/EA-SPORTS-FIFA-15-Available-Now-in-North-America/default.aspx) documents football and PS4 availability; the [PlayStation listing](https://store.playstation.com/en-us/concept/220518) describes match-responsive players. Exact FIFA15 and EA SPORTS FIFA 15 aliases identify this edition; FIFA 16 and FIFA 15 Demo remain unknown. |
| FIFA 17 | Sports, Football (Soccer) | [EA launch announcement](https://news.ea.com/press-releases/press-releases-details/2016/Make-Your-Mark-in-EA-SPORTS-FIFA-17-Available-Now-Worldwide/default.aspx) documents football and PS4's Alex Hunter story. |
| The Last Guardian | Action, Adventure | [PlayStation product page](https://www.playstation.com/en-us/games/the-last-guardian/) supplies genre labels and the boy/creature premise. |
| Bound | Platformer, 3D Platformer | [Plastic creative director's announcement](https://blog.playstation.com/2015/12/03/bound-revealed-for-ps4/) explicitly calls it a narrative 3D platformer with a dancer protagonist. |
| Guilty Gear Xrd -Revelator- | Fighting, 2D Fighter, Anime | [PS4 listing](https://store.playstation.com/FR-fr/product/EP4293-CUSA04759_00-GGXRDREVEU000100) identifies 2D fighting; [developer announcement](https://www.arcsystemworks.com/guilty-gear-xrd-revelator-available-today-on-steam/) documents anime-style animation. No REV 2 content is attributed. |
| Persona 5 | RPG, JRPG | [Atlus original product page](https://atlus.com/games/persona5/) explicitly identifies JRPG and the Phantom Thieves premise. Royal is separate. |
| Shadow of the Colossus | Action, Adventure | [PS4 product listing](https://store.playstation.com/en-us/product/UP9000-CUSA08034_00-SOTC0000000000US) identifies the remake and its sword/bow quest. |
| UNDER NIGHT IN-BIRTH Exe:Late[st] | Fighting, 2D Fighter, Arcade | [Aksys PS4 page](https://www.aksysgames.com/products/ps4-unist/) identifies 2D controls and Hollow Night; [store listing](https://store.playstation.com/en-us/product/UP1024-CUSA09405_00-UNIEXEST00000000) supplies Arcade/Fighting genres. Exe:Late[cl-r] is separate. |
| The Last of Us Part II | Action, Adventure, Stealth | [Original PS4 page](https://www.playstation.com/en-us/games/the-last-of-us-part-ii/) describes combat, crafting and stealth. Remastered remains separate. |
| Marvel's Spider-Man | Action, Adventure, Open World | [Sony's 2018 PS4 launch announcement](https://blog.ja.playstation.com/2018/09/07/20180907-spiderman-2/) explicitly describes open-world action adventure. This dated source avoids the current English product page's PS5 remaster merchandising. |
| Crash Team Racing Nitro-Fueled | Racing | [Official game site](https://www.crashbandicoot.com/crashteamracing) documents the rebuilt kart racer and customizable karts. The original Crash Team Racing is not an alias. |
| Tekken 6 | Fighting | [Bandai Namco store listing](https://store.playstation.com/en-us/product/UP0700-PPSA07707_00-TEKKEN6000000000) describes the PSP conversion, hand-to-hand combat and customization. Only shared game mechanics are used; no port-specific modes or online availability are claimed. The existing facet extractor recognizes Tekken by name. |
| ASTRO's PLAYROOM | Platformer, Action | [Sony product listing](https://store.playstation.com/en-us/product/IP9100-PPSA01325_00-PREINMASTER00000/) calls it a platformer and describes DualSense features and PlayStation collectibles. |
| Demon's Souls | Action RPG, RPG, Dark Fantasy | [PlayStation Direct genre labels](https://direct.playstation.com/en-us/buy-games/demons-souls-ps5) and [PS5 product page](https://www.playstation.com/en-us/games/demons-souls/) support the tags and Boletaria premise. Souls-like classification remains available through the existing name-based facet. |
| Grand Theft Auto V (PlayStation 5) | Action, Adventure, Open World | [Official PlayStation page](https://www.playstation.com/en-us/games/grand-theft-auto-v/) describes the PS5 version, genres and open world. GTA Online is not an alias. |
| R4 Ridge Racer Type 4 | Racing | [Bandai Namco store listing](https://store.playstation.com/en-us/concept/10005099) identifies racing and the fourth series entry. No emulation/peripheral capabilities are inferred. |
| Sword of the Sea | Adventure, Exploration | [Official product page](https://www.playstation.com/en-us/games/sword-of-the-sea/) describes surfing, exploration and restoring an ocean. A sword in the name does not result in a combat/RPG tag. |
| Dragon Age: Inquisition | RPG, Action RPG, Open World, Party-Based RPG | [EA product page](https://www.ea.com/games/dragon-age/dragon-age-inquisition) explicitly describes action RPG, multi-region open world and a party of heroes. Marketing now includes GOTY; no expansion content is attributed to the bare title. |
| Resident Evil Revelations 2 | Horror, Survival Horror | [Capcom's PlayStation listing](https://www.playstation.com/en-us/games/resident-evil-revelations-2/) describes the four-episode survival-horror game. The page sells Episode One; metadata does not imply ownership or completion of all episodes. |
| Red Dead Redemption 2 | Action, Adventure | [Official PS4 page](https://www.playstation.com/en-us/games/red-dead-redemption-2/) supplies genre labels and the 1899 Arthur Morgan premise. |
| GreedFall | RPG, Adventure, Action | [Developer page](https://www.spiders-games.com/our-games/greedfall/) supplies RPG and alternative quest approaches; [publisher page](https://www.focus-entmt.com/en/games/greedfall?lang=en) supplies Adventure/Action. No Gold Edition expansion is implied. |
| Guilty Gear -Strive- | Fighting, 2D Fighter, Anime | [Developer product page](https://www.arcsystemworks.com/game/guilty-gear-strive/) documents the game; [Sony tournament announcement](https://blog.playstation.com/?p=350455) explicitly calls it a 2D anime fighter. |

The five final game identities above that Sony may label with an unknown category are Dragon Age: Inquisition, Resident Evil Revelations 2, Red Dead Redemption 2, GreedFall and Guilty Gear -Strive-. Recognition validates only that these exact public titles are games. It does not turn every unknown-category record into a game.

FIFA 15 extends coverage for game evidence that may be present only in trophy-title history. Recognition does not invent a played-game record, playtime or completed match.

## Maintenance and verification

Add a game only after reading a publisher/developer/PlayStation source for that exact identity. Keep the source URL on the entry, update this table, and add positive recognition plus any relevant negative edition examples. Avoid deriving tags from user reviews embedded in store pages. An unavailable source should lead to a replacement primary source or reduced coverage, never guessed metadata.

From `backend`, run `.venv/Scripts/python.exe -m pytest tests/profile/test_playstation_metadata.py -q`. These tests exercise all curated identities, typographic aliases, unknown/media exclusions, remake/collection/DLC boundaries, immutable shared values, and projection into existing Bloodborne facets. They make no network or database calls. The integrating task runs the complete application suites.
