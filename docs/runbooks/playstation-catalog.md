# PlayStation discovery catalog

Public-source review date: **2026-10-19**.

`backend/src/hyperion/catalog/playstation_registry.py` supplies a curated recommendation
candidate set independent of any account's history. Its 78 entries include all 26
identities in the existing [PlayStation metadata registry](playstation-metadata.md),
32 additional console/discovery releases, and 20 more third-party PlayStation releases.
This gives discovery candidates beyond games already played, including platformers,
racing, creative games, action adventures, RPGs, fighters and cooperative hunting games.
It is not an exhaustive PlayStation catalog.

## Data contract

`PLAYSTATION_CATALOG` is a tuple of frozen `PlaystationCatalogEntry` records:

- `catalog_id`: stable internal `playstation:<slug>` identity, never a Sony or Steam ID.
- `name`: display name for the specific release or collection.
- `platforms`: reviewed native release labels (`PS4`, `PS5`). Backwards compatibility
  does not create another native platform label. These are not exclusivity claims.
- `tags`: conservative recommendation vocabulary supported by official descriptions.
  These are editorial classifications, not scraped community tags or user preferences.
- `source_urls`: public primary evidence. The first URL is an official PlayStation
  game, product or concept page suitable for **View on PlayStation**. Blog sources
  are secondary provenance; they are not accepted publication destinations.
  It does not promise a checkout, stock, regional availability or working online modes.
- `description`: a brief factual paraphrase. The 26 previously reviewed descriptions
  and tags are reused from the metadata registry.
- `release_year`: the reviewed release year for this edition's earliest listed console
  release when clear; `None` when a source's edition/date is ambiguous. It is not a
  separate release date for every platform. Existing metadata entries leave it unknown.
- `aliases`: explicit names that identify this exact release. Normalization handles
  Unicode presentation, punctuation, capitalization and trademark signs, but does not
  remove edition words or infer franchise relationships.
- `steam_names`: an explicit same-release equivalence allowlist for joining a unique
  existing Steam record by normalized exact name. A matching name is not a provider ID.
- `cover_url`: optional artwork URL observed in official PlayStation page images or
  OpenGraph metadata. No URL patterns or asset identifiers were invented.

The registry contains 40 entries with explicit Steam equivalences and 29 with official
artwork. Entries without artwork can use the application title fallback. Sources may
change their branding or asset selection independently of the stable catalog identity.
The registry contains no account identifiers, ownership, playtime, price, review score,
provider application ID or invented personalization signal. Normal imports do not fetch
pages or connect to a database; this is reviewed data, not a runtime scraper.

## Edition and availability boundaries

- Original `Until Dawn` means the 2015 PS4 release. It does not merge with the PC/PS5
  remake. The same caution separates original Marvel's Spider-Man from Remastered,
  The Last of Us Remastered from Part I, and The Last of Us Part II from Part II Remastered.
- Persona 5 and Persona 5 Royal are distinct records. Only Royal has a Steam mapping.
- Ratchet & Clank (2016), MediEvil (2019), Shadow of the Colossus (2018) and Demon's
  Souls (2020) have explicit edition identities; platform-qualified aliases do not
  accidentally match their earlier releases.
- Uncharted: The Nathan Drake Collection and Legacy of Thieves Collection contain
  different games and remain separate. Individual games do not inherit a collection ID.
- Horizon Forbidden West's base console release does not merge with PC Complete Edition.
  Horizon Zero Dawn Remastered and Ghost of Tsushima Director's Cut do have explicit
  matching-edition Steam mappings.
- Dragon Age: Inquisition's existing history identity does not assert GOTY ownership.
  The [current PC store description](https://store.steampowered.com/app/1222690/)
  explicitly includes the GOTY expansion bundle, so no base-to-bundle merge is declared.
- UNDER NIGHT IN-BIRTH Exe:Late[st] is retained. Its former
  [Steam destination](https://store.steampowered.com/app/801630/)
  now advertises Exe:Late[cl-r]; no equivalence to that different release is asserted.
- Sekiro's Steam GOTY label is allowed because Activision documents the additions as a
  [free update to PS4, Xbox One and PC](https://support.activision.com/sekiro/articles/boss-rematches-gauntlet-and-more-added-to-sekiro).
- Monster Hunter: World does not imply Iceborne ownership. Elden Ring does not imply
  Shadow of the Erdtree, and Cyberpunk 2077 does not imply Phantom Liberty ownership.
- FIFA 15 and FIFA 17 remain useful identities even when a regional store cannot sell
  them. Information links preserve provenance; they are not buy recommendations.
  Dragon Age: Inquisition links to its exact base PS4 product, also marked unavailable
  in that region. The original Spider-Man links to its UK PS4 game overview; the
  page can also advertise other editions, without changing this entry's identity.
- No online-feature availability is inferred from a historical product page. Killzone
  Shadow Fall, Gravity Rush 2 and Tearaway Unfolded have retired online functionality;
  their entries describe the core games without promising those services.

The 20-title third-party expansion uses Armored Core VI and Monster Hunter: World
instead of inferring equivalence across Nioh 2 Complete Edition or the currently
rebranded Witcher 3 page. More releases can be added when the precise edition has
reviewed evidence. Matching an existing release never needs a fabricated provider ID.

## Source register

Each row links the actual destination used by the catalog. Additional links provide
publisher/developer evidence, original metadata provenance or same-release PC evidence.
Only official PlayStation, publisher/developer sites and publisher-controlled Steam
store listings were used. Steam community tags, reviews and inferred popularity were
not used as factual genre evidence. Prices and account data are not stored in the registry.

### Existing reviewed identities

| Release | Native platforms | Explicit Steam name | Public sources |
| --- | --- | --- | --- |
| Bloodborne | PS4 | — | [PlayStation](https://www.playstation.com/en-us/games/bloodborne/); [Evidence 1](https://blog.playstation.com/2018/10/25/playstation-now-6-classic-horror-games-to-download-for-ps4/) |
| The Last of Us Remastered | PS4 | — | [PlayStation](https://www.playstation.com/en-us/games/the-last-of-us-remastered/) |
| Until Dawn | PS4 | — | [PlayStation](https://store.playstation.com/en-us/product/UP9000-CUSA00359_00-UNTILDAWN0000001/) |
| Uncharted: The Nathan Drake Collection | PS4 | — | [PlayStation](https://store.playstation.com/en-us/product/UP9000-CUSA02320_00-UNCHARTEDTRILOGY/); [Evidence 1](https://www.playstation.com/en-us/uncharted/) |
| FIFA 15 | PS4 | — | [PlayStation](https://store.playstation.com/en-us/concept/220518); [Evidence 1](https://news.ea.com/press-releases/press-releases-details/2014/EA-SPORTS-FIFA-15-Available-Now-in-North-America/default.aspx) |
| FIFA 17 | PS4 | — | [PlayStation](https://store.playstation.com/en-us/concept/201407); [Evidence 1](https://news.ea.com/press-releases/press-releases-details/2016/Make-Your-Mark-in-EA-SPORTS-FIFA-17-Available-Now-Worldwide/default.aspx) |
| The Last Guardian | PS4 | — | [PlayStation](https://www.playstation.com/en-us/games/the-last-guardian/) |
| Bound | PS4 | — | [PlayStation](https://store.playstation.com/en-us/concept/214367); [Evidence 1](https://blog.playstation.com/2015/12/03/bound-revealed-for-ps4/) |
| Guilty Gear Xrd -Revelator- | PS4 | GUILTY GEAR Xrd -REVELATOR- | [PlayStation](https://store.playstation.com/FR-fr/product/EP4293-CUSA04759_00-GGXRDREVEU000100); [Evidence 1](https://www.arcsystemworks.com/guilty-gear-xrd-revelator-available-today-on-steam/) |
| Persona 5 | PS4 | — | [PlayStation](https://store.playstation.com/en-us/product/UP2611-CUSA05877_00-PERSONA512345678); [Evidence 1](https://atlus.com/games/persona5/) |
| Shadow of the Colossus | PS4 | — | [PlayStation](https://store.playstation.com/en-us/product/UP9000-CUSA08034_00-SOTC0000000000US) |
| UNDER NIGHT IN-BIRTH Exe:Late[st] | PS4 | — | [PlayStation](https://store.playstation.com/en-us/product/UP1024-CUSA09405_00-UNIEXEST00000000); [Evidence 1](https://www.aksysgames.com/products/ps4-unist/) |
| The Last of Us Part II | PS4 | — | [PlayStation](https://www.playstation.com/en-us/games/the-last-of-us-part-ii/) |
| Marvel's Spider-Man | PS4 | — | [PlayStation](https://www.playstation.com/en-gb/games/marvels-spider-man/); [Evidence 1](https://blog.ja.playstation.com/2018/09/07/20180907-spiderman-2/); [Evidence 2](https://blog.playstation.com/2018/09/07/marvels-spider-man-swings-into-stores/) |
| Crash Team Racing Nitro-Fueled | PS4 | — | [PlayStation](https://www.playstation.com/en-gb/games/crash-team-racing-nitro-fueled/); [Evidence 1](https://www.crashbandicoot.com/crashteamracing) |
| Tekken 6 | PS4, PS5 | — | [PlayStation](https://store.playstation.com/en-us/product/UP0700-PPSA07707_00-TEKKEN6000000000) |
| ASTRO's PLAYROOM | PS5 | — | [PlayStation](https://store.playstation.com/en-us/product/IP9100-PPSA01325_00-PREINMASTER00000/) |
| Demon's Souls | PS5 | — | [PlayStation](https://www.playstation.com/en-us/games/demons-souls/); [Evidence 1](https://direct.playstation.com/en-us/buy-games/demons-souls-ps5) |
| Grand Theft Auto V (PlayStation 5) | PS5 | — | [PlayStation](https://www.playstation.com/en-us/games/grand-theft-auto-v/) |
| R4 Ridge Racer Type 4 | PS4, PS5 | — | [PlayStation](https://store.playstation.com/en-us/concept/10005099) |
| Sword of the Sea | PS5 | Sword of the Sea | [PlayStation](https://www.playstation.com/en-us/games/sword-of-the-sea/); [Evidence 1](https://store.steampowered.com/app/2453160/) |
| Dragon Age: Inquisition | PS4 | — | [PlayStation](https://store.playstation.com/en-gb/product/EP0006-CUSA00503_00-DAINQUISITION000); [Evidence 1](https://www.ea.com/games/dragon-age/dragon-age-inquisition); [Evidence 2](https://blog.playstation.com/2014/11/16/the-drop-new-playstation-games-for-11182014/) |
| Resident Evil Revelations 2 | PS4 | Resident Evil Revelations 2 | [PlayStation](https://www.playstation.com/en-us/games/resident-evil-revelations-2/); [Evidence 1](https://store.steampowered.com/app/287290/) |
| Red Dead Redemption 2 | PS4 | Red Dead Redemption 2 | [PlayStation](https://www.playstation.com/en-us/games/red-dead-redemption-2/); [Evidence 1](https://store.rockstargames.com/game/buy-red-dead-redemption-2) |
| GreedFall | PS4, PS5 | GreedFall | [PlayStation](https://www.playstation.com/en-us/games/greedfall/); [Evidence 1](https://www.spiders-games.com/our-games/greedfall/); [Evidence 2](https://www.focus-entmt.com/en/games/greedfall?lang=en); [Evidence 3](https://www.spiders-games.com/our-games/greedfall/); [Evidence 4](https://store.steampowered.com/app/606880/) |
| Guilty Gear -Strive- | PS4, PS5 | GUILTY GEAR -STRIVE- | [PlayStation](https://store.playstation.com/en-us/product/UP0036-PPSA02181_00-GGSTPS5US0000100/); [Evidence 1](https://www.arcsystemworks.com/game/guilty-gear-strive/); [Evidence 2](https://blog.playstation.com/?p=350455) |

### Additional console/discovery releases

| Release | Native platforms | Explicit Steam name | Public sources |
| --- | --- | --- | --- |
| ASTRO BOT | PS5 | — | [PlayStation](https://www.playstation.com/en-us/games/astro-bot/) |
| Gran Turismo 7 | PS4, PS5 | — | [PlayStation](https://www.playstation.com/en-us/games/gran-turismo-7/) |
| Dreams | PS4 | — | [PlayStation](https://www.playstation.com/en-us/games/dreams/) |
| inFAMOUS Second Son | PS4 | — | [PlayStation](https://www.playstation.com/en-us/games/infamous-second-son/) |
| inFAMOUS First Light | PS4 | — | [PlayStation](https://store.playstation.com/en-us/concept/202140) |
| Gravity Rush Remastered | PS4 | — | [PlayStation](https://store.playstation.com/en-us/concept/226357/) |
| Gravity Rush 2 | PS4 | — | [PlayStation](https://www.playstation.com/en-us/games/gravity-rush-2/) |
| Ratchet & Clank (2016) | PS4 | — | [PlayStation](https://www.playstation.com/en-us/games/ratchet-and-clank/) |
| Sackboy: A Big Adventure | PS4, PS5 | Sackboy: A Big Adventure | [PlayStation](https://www.playstation.com/en-us/games/sackboy-a-big-adventure/); [Evidence 1](https://www.playstation.com/en-us/games/sackboy-a-big-adventure/pc/) |
| Tearaway Unfolded | PS4 | — | [PlayStation](https://www.playstation.com/en-us/games/tearaway-unfolded/) |
| WipEout Omega Collection | PS4 | — | [PlayStation](https://www.playstation.com/en-us/games/wipeout-omega-collection/) |
| Concrete Genie | PS4 | — | [PlayStation](https://www.playstation.com/en-us/games/concrete-genie/) |
| MediEvil (2019) | PS4 | — | [PlayStation](https://www.playstation.com/en-us/games/medievil/) |
| Killzone Shadow Fall | PS4 | — | [PlayStation](https://store.playstation.com/en-us/product/UP9000-CUSA00190_00-KZ4RELEASE000041) |
| The Order: 1886 | PS4 | — | [PlayStation](https://store.playstation.com/en-us/product/UP9000-CUSA00785_00-TO1886GAME000000) |
| Knack 2 | PS4 | — | [PlayStation](https://www.playstation.com/en-us/games/knack-2/) |
| Returnal | PS5 | Returnal | [PlayStation](https://www.playstation.com/en-us/games/returnal/); [Evidence 1](https://www.playstation.com/en-us/games/returnal/pc/) |
| Ratchet & Clank: Rift Apart | PS5 | Ratchet & Clank: Rift Apart | [PlayStation](https://www.playstation.com/en-us/games/ratchet-and-clank-rift-apart/) |
| God of War (2018) | PS4 | God of War | [PlayStation](https://www.playstation.com/en-us/games/god-of-war/); [Evidence 1](https://www.playstation.com/en-us/games/god-of-war/pc/) |
| God of War Ragnarök | PS4, PS5 | God of War Ragnarök; God of War Ragnarok | [PlayStation](https://www.playstation.com/en-us/games/god-of-war-ragnarok/) |
| Horizon Zero Dawn Remastered | PS5 | Horizon Zero Dawn Remastered | [PlayStation](https://www.playstation.com/en-us/games/horizon-zero-dawn/) |
| Horizon Forbidden West | PS4, PS5 | — | [PlayStation](https://www.playstation.com/en-us/games/horizon-forbidden-west/) |
| Ghost of Tsushima Director's Cut | PS4, PS5 | Ghost of Tsushima DIRECTOR'S CUT | [PlayStation](https://www.playstation.com/en-us/games/ghost-of-tsushima/); [Evidence 1](https://www.playstation.com/en-us/games/ghost-of-tsushima/pc/) |
| Ghost of Yōtei | PS5 | — | [PlayStation](https://www.playstation.com/en-us/games/ghost-of-yotei/) |
| Death Stranding 2: On the Beach | PS5 | — | [PlayStation](https://www.playstation.com/en-us/games/death-stranding-2-on-the-beach/) |
| Stellar Blade | PS5 | Stellar Blade | [PlayStation](https://www.playstation.com/en-us/games/stellar-blade/); [Evidence 1](https://www.playstation.com/en-us/games/stellar-blade/pc/) |
| The Last of Us Part I | PS5 | The Last of Us Part I | [PlayStation](https://www.playstation.com/en-us/games/the-last-of-us-part-i/); [Evidence 1](https://www.playstation.com/en-us/games/the-last-of-us-part-i/pc/) |
| The Last of Us Part II Remastered | PS5 | The Last of Us Part II Remastered | [PlayStation](https://www.playstation.com/en-us/games/the-last-of-us-part-ii-remastered/); [Evidence 1](https://blog.playstation.com/2024/12/12/the-last-of-us-part-ii-remastered-comes-to-pc-april-3-2025/) |
| Uncharted: Legacy of Thieves Collection | PS5 | UNCHARTED: Legacy of Thieves Collection | [PlayStation](https://www.playstation.com/en-us/games/uncharted-legacy-of-thieves-collection/) |
| Marvel's Spider-Man: Miles Morales | PS4, PS5 | Marvel's Spider-Man: Miles Morales | [PlayStation](https://www.playstation.com/en-us/games/marvels-spider-man-miles-morales/); [Evidence 1](https://www.playstation.com/en-us/games/marvels-spider-man-miles-morales/pc/) |
| Marvel's Spider-Man 2 | PS5 | Marvel's Spider-Man 2 | [PlayStation](https://www.playstation.com/en-us/games/marvels-spider-man-2/); [Evidence 1](https://www.playstation.com/en-us/support/games/marvels-spider-man-2-pc-support/) |
| Detroit: Become Human | PS4 | Detroit: Become Human | [PlayStation](https://www.playstation.com/en-us/games/detroit-become-human/); [Evidence 1](https://www.quanticdream.com/en/detroit-become-human); [Evidence 2](https://store.steampowered.com/app/1222140/) |

### Additional third-party releases

| Release | Native platforms | Explicit Steam name | Public sources |
| --- | --- | --- | --- |
| Elden Ring | PS4, PS5 | ELDEN RING | [PlayStation](https://www.playstation.com/en-us/games/elden-ring/); [Evidence 1](https://store.steampowered.com/app/1245620/) |
| Dark Souls III | PS4 | DARK SOULS III | [PlayStation](https://www.playstation.com/en-us/games/dark-souls-iii/); [Evidence 1](https://store.steampowered.com/app/374320/) |
| Sekiro: Shadows Die Twice | PS4 | Sekiro: Shadows Die Twice - GOTY Edition | [PlayStation](https://www.playstation.com/en-us/games/sekiro-shadows-die-twice/); [Evidence 1](https://store.steampowered.com/app/814380/); [Evidence 2](https://support.activision.com/sekiro/articles/boss-rematches-gauntlet-and-more-added-to-sekiro) |
| Lies of P | PS4, PS5 | Lies of P | [PlayStation](https://www.playstation.com/en-us/games/lies-of-p/); [Evidence 1](https://store.steampowered.com/app/1627720/) |
| Armored Core VI: Fires of Rubicon | PS4, PS5 | ARMORED CORE VI FIRES OF RUBICON | [PlayStation](https://www.playstation.com/en-us/games/armored-core-6-fires-of-rubicon/); [Evidence 1](https://store.steampowered.com/app/1888160/) |
| Final Fantasy XVI | PS5 | FINAL FANTASY XVI | [PlayStation](https://www.playstation.com/en-us/games/final-fantasy-xvi/); [Evidence 1](https://store.steampowered.com/app/2515020/) |
| Final Fantasy VII Rebirth | PS5 | FINAL FANTASY VII REBIRTH | [PlayStation](https://www.playstation.com/en-us/games/final-fantasy-vii-rebirth/); [Evidence 1](https://store.steampowered.com/app/2909400/) |
| Metaphor: ReFantazio | PS4, PS5 | Metaphor: ReFantazio | [PlayStation](https://www.playstation.com/en-us/games/metaphor-refantazio/); [Evidence 1](https://store.steampowered.com/app/2679460/) |
| Persona 5 Royal | PS4, PS5 | Persona 5 Royal | [PlayStation](https://www.playstation.com/en-us/games/persona-5-royal/); [Evidence 1](https://store.steampowered.com/app/1687950/) |
| Persona 3 Reload | PS4, PS5 | Persona 3 Reload | [PlayStation](https://www.playstation.com/en-us/games/persona-3-reload/); [Evidence 1](https://store.steampowered.com/app/2161700/) |
| Street Fighter 6 | PS4, PS5 | Street Fighter 6 | [PlayStation](https://www.playstation.com/en-us/games/street-fighter-6/); [Evidence 1](https://store.steampowered.com/app/1364780/) |
| Tekken 8 | PS5 | TEKKEN 8 | [PlayStation](https://www.playstation.com/en-us/games/tekken-8/); [Evidence 1](https://store.steampowered.com/app/1778820/) |
| Mortal Kombat 1 | PS5 | Mortal Kombat 1 | [PlayStation](https://www.playstation.com/en-us/games/mortal-kombat-1/); [Evidence 1](https://store.steampowered.com/app/1971870/) |
| Dragon Ball: Sparking! Zero | PS5 | DRAGON BALL: Sparking! ZERO | [PlayStation](https://www.playstation.com/en-us/games/dragon-ball-sparking-zero/); [Evidence 1](https://store.steampowered.com/app/1790600/) |
| Monster Hunter Wilds | PS5 | Monster Hunter Wilds | [PlayStation](https://www.playstation.com/en-us/games/monster-hunter-wilds/); [Evidence 1](https://store.steampowered.com/app/2246340/) |
| Black Myth: Wukong | PS5 | Black Myth: Wukong | [PlayStation](https://www.playstation.com/en-us/games/black-myth-wukong/); [Evidence 1](https://store.steampowered.com/app/2358720/) |
| Clair Obscur: Expedition 33 | PS5 | Clair Obscur: Expedition 33 | [PlayStation](https://www.playstation.com/en-us/games/clair-obscur--expedition-33/); [Evidence 1](https://store.steampowered.com/app/1903340/) |
| Baldur's Gate 3 | PS5 | Baldur's Gate 3 | [PlayStation](https://www.playstation.com/en-us/games/baldurs-gate-3/); [Evidence 1](https://store.steampowered.com/app/1086940/) |
| Cyberpunk 2077 | PS4, PS5 | Cyberpunk 2077 | [PlayStation](https://www.playstation.com/en-us/games/cyberpunk-2077/); [Evidence 1](https://store.steampowered.com/app/1091500/) |
| Monster Hunter: World | PS4 | Monster Hunter: World | [PlayStation](https://www.playstation.com/en-us/games/monster-hunter-world/); [Evidence 1](https://store.steampowered.com/app/582010/) |

## Beyond the reviewed registry

The 78 reviewed entries are not the whole PlayStation scope any more. `python -m
hyperion.catalog playstation-catalog` labels Steam rows IGDB records as released on PS4/PS5 and
publishes IGDB-cited PlayStation-native rows (`playstation:igdb-<id>`); see
[playstation-igdb-catalog.md](playstation-igdb-catalog.md). The reviewed registry keeps
precedence everywhere, and the order matters: run that command **before** publishing a registry
entry whose title an IGDB-native row already holds. `publish-playstation` refuses such an entry
until the command has withdrawn the IGDB row as `registry_owned`.

## Updating and checking

1. Read the official release/product description and native platform labels. Keep a
   durable official PlayStation destination as the first source. A confirmed redirect
   is acceptable when it still identifies the same release; never guess a product ID.
2. Use a distinct internal slug for a materially different remake, remaster, edition
   or collection. Add only exact history aliases. Leave uncertain fields unset.
3. Add a Steam equivalence only after verifying the same release and recording its
   official source. Publication must reject ambiguous matches instead of guessing.
4. Add a few supported tags and a short paraphrase. Do not copy marketing paragraphs,
   availability claims, review ratings, prices or user-generated tags.
5. If artwork is useful, copy an observed public official image URL; omit it if unknown.
6. Extend catalog contract and edition-boundary tests, then run the isolated checks.

From the selected checkout root (PowerShell):

```powershell
& backend/.venv/Scripts/python.exe -m pytest --noconftest backend/tests/catalog/test_playstation_registry.py -q
& backend/.venv/Scripts/python.exe -m ruff check backend/src/hyperion/catalog/playstation_registry.py backend/tests/catalog/test_playstation_registry.py
& backend/.venv/Scripts/python.exe -m ruff format --check backend/src/hyperion/catalog/playstation_registry.py backend/tests/catalog/test_playstation_registry.py
```

`--noconftest` keeps these pure data tests independent of the shared application/database
fixtures. Publication, platform filtering, recommendation behavior and UI tests belong
to the integration change; no live service is needed to validate this registry.

## Publishing the catalog

Apply additive migration `0015_cross_platform_catalog` through the existing private
release procedure, with API/worker stopped and a verified database backup first.
Use the pinned backend image and its protected runtime configuration; do not copy
credentials into commands or source files. The image must contain the verified local
encoder. Then run this command inside that configured backend environment:

```text
python -m hyperion.catalog publish-playstation
```

Publication validates the complete registry before changing rows. Unique explicit
Steam matches retain their positive Steam ID and gain PlayStation availability and
links. Other releases receive stable negative **internal catalog keys**, never Sony
or Steam provider IDs. The public identity is `playstation:<slug>`. Never pass those
internal keys to a Steam endpoint or construct Steam artwork URLs from them.

Public features and embeddings are retained immutably; publication changes the catalog
version once per meaningful batch. Repeat publication should report `changed=0`.
An ambiguous match, key collision or later Steam release conflicting with an existing
native identity aborts the transaction for review. Do not resolve it by deleting or
rekeying historical recommendations, feedback or profile snapshots.

Verify the actual number of native and merged entries in the target catalog, preserved
historical report fingerprints, and new recommendations through the normal UI before
finishing the release. All platforms, PlayStation and PC filter candidate availability;
the same full connected history continues to inform every selection. The published
registry is account-independent and does not infer a current license from play history.
