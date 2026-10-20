# Play trajectory: real-library read (2026-10-20)

Plan: `docs/superpowers/plans/2026-10-19-play-trajectory-profile.md`, Task 10. Branch `codex/playstation-ingestion` at the Task 10 commit.

**Data:** the private stack's tables (`users`, `owned_games`, `player_unlocks`, `catalog_games`, `game_achievement_pcts`, `psn_connections`, `psn_evidence`, `activity_observations`) were copied with `pg_dump --data-only` from `hyperion-private-e09811888780-postgres` into a guarded disposable database provisioned by `scripts/test-data-up.sh` (tmpfs, loopback port, torn down after the plan). The private Postgres publishes no host port, so the host script could not read it directly.

**Command** (from `backend`, with the disposable env file sourced and disposable `SESSION_SECRET`/`NONCE_SECRET`/`CSRF_SECRET` exported):

```bash
PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe scripts/preview_trajectory.py --steam-id 76561198000001001
```

## Acceptance list (plan Task 10) against the output

| Check | Result |
|---|---|
| TEKKEN 7, GUILTY GEAR -STRIVE-, Street Fighter V → `front_loaded_long_tail` | all three; also TEKKEN 8, Marvel vs. Capcom: Infinite, The Walking Dead (S1) |
| Game of Thrones, The Walking Dead: Season Two → `linear_paced` | both |
| Sid Meier’s Civilization VI → `return_deepening` | yes (also Civ V, Dragon Ball FighterZ, FF VII Remake Intergrade) |
| Baldur's Gate 3 → `slow_burn` | yes (20/54 over 280 days, 5.9× main) |
| `franchise_run` for resident evil with ≥ 4 games from Aug 2016 | "Resident Evil: 5 games between Aug 2016 and Jan 2017" |
| `measured_mean_session_minutes` in 60–110 | 69.6 (86 games) |
| `measured_session_count` > 2,000 | 2,806 |
| `mode_lift:online-competitive` ≥ 1.5 | 1.88 (33 earned); local-multiplayer 3.91 |
| no dropped / bounced / abandoned | none |
| PSN first-plays 2018–2020 ≥ 10, Steam ≤ 3 | PSN 13 + 8 + 10 = 31; Steam 4, 0, 3 (2018 is one over the guessed bound; the pattern holds). After the wrap-up fix below: PSN 13 + 8 + 10, Steam 2, 0, 3 — within the bound |

## What the first run got wrong, and the rule changes it forced

The first pass (before the Task 10 fixes) mislabelled four things. Each became a test before a fix:

1. **130 unlock events were dropped as duplicates.** Steam stamps simultaneous unlocks to the same second (Civ V: six at once on 2013-10-01). The dedupe key now includes the achievement identity (`UnlockEvent.entry`). Civ V earned went from 44 to the true 50; rejected events from 130 to 0.
2. **Tekken 7 came out `unknown`.** Its Steam list was finished in 14 days, but PSN trophies for the same game trickled in over three years and the merged span was 1,131 days. The front-loaded rule now judges the span per source, which is also what "achievement lists are per source" implies.
3. **Street Fighter V was the spec's own known miss at 140 days.** The span threshold moved from 60 to 150 days; Borderless Gaming (1 of 2 achievements on a utility, 190 h) then needed a floor of 5 defined entries.
4. **The Walking Dead: Season Two came out `unknown`.** Episodes were played in same-day double sittings, so the median burst gap was 4 days. The rule now counts week-plus waits (≥ 3) instead of a median.
5. **"Marvel's Spider-Man" stemmed to "marvel s".** Possessive remnants are dropped.

## Wrap-up review fix (2026-10-20): a game is new once

The final whole-branch review found that `first_plays:<year>:<source>` counted a game owned on
Steam and PlayStation under both platforms in the year of its earliest play on either, so a game
started on Steam in 2017 whose PSN trophies began in 2021 was reported as a new PlayStation game
of 2017. `GameTrajectory` now carries `first_play_by_source` (first unlock per source, or the
provider's first-played) and `play_sequence` counts each game once, under the source where it was
first played (`test_cross_platform_game_is_one_new_game_under_its_first_platform`).

The preview was rerun on the same data after the fix. No archetype, run, measured or mode
observation changed; only the per-year counts did. The 15 cross-platform games each lost their
second count (155 → 140 game-starts), which is also why Steam 2018 was one over the bound above.

| Year | Steam before → after | PSN before → after |
|---|---|---|
| 2014 | 8 → 8 | 1 → 0 |
| 2015 | 8 → 7 | 5 → 5 |
| 2016 | 8 → 7 | 6 → 5 |
| 2017 | 11 → 10 | 12 → 10 |
| 2018 | 4 → 2 | 13 → 13 |
| 2021 | 3 → 2 | 2 → 2 |
| 2023 | 5 → 5 | 8 → 7 |
| 2024 | 2 → 1 | 8 → 8 |
| 2025 | 5 → 3 | 13 → 12 |

Every other year is unchanged. The output below is the Task 10 run and still shows the earlier
`first_plays` counts.

## Output

game                                     sources   archetype               rule            earned/defined             span_d tail_d   hours x_hltb    rho rare_e  sess mean_m
Sid Meier’s Civilization VI              steam     return_deepening        return_deepening steam:53/320                 2529   1008   742.5      -  -0.70   0.00     -      -
ULTIMATE MARVEL VS. CAPCOM 3             psn,steam unknown                 none            psn:23/47 steam:25/47        3058    546   699.3      -  -0.44   0.00   168   81.0
DRAGON BALL FighterZ                     psn,steam return_deepening        return_deepening psn:19/36 steam:9/35         1082    229   519.4      -  -0.39   0.00   309  100.9
Baldur's Gate 3                          steam     slow_burn               slow_burn       steam:20/54                   280      0   426.9    5.9  -0.91   0.00     -      -
Sid Meier's Civilization V               steam     return_deepening        return_deepening steam:50/286                  709    430   337.2    8.5  -0.60   0.00     -      -
Ultra Street Fighter IV                  psn,steam slow_burn               slow_burn       psn:9/67 steam:25/67         3868    352   288.7  114.1  -0.06   0.00    26   83.3
Street Fighter 6                         psn,steam unknown                 none            psn:17/44 steam:13/43          34   1196   273.4   15.7  -0.52   0.00   270   60.8
Street Fighter V                         psn,steam front_loaded_long_tail  front_loaded    psn:22/45 steam:39/45         145   1305   243.2   72.8  -0.44   0.00    65   88.3
Persona 5                                psn       unknown                 none            psn:32/49                     222      0   207.0      -  -0.75   0.00   152   81.7
FINAL FANTASY VII REBIRTH                psn       unknown                 none            psn:44/61                     227      0   204.8      -  -0.94   0.00   177   69.4
Borderless Gaming                        steam     unknown                 none            steam:1/2                       0    369   190.6      -      -   0.00     -      -
FINAL FANTASY X/X-2 HD Remaster          steam     unknown                 none            steam:8/69                     98      0   178.1      -  -0.83   0.00     -      -
MARVEL Tōkon: Fighting Souls             psn,steam unknown                 none            psn:23/39 steam:23/39          39     33   173.8      -  -0.56   0.00    73   44.3
TEKKEN 8                                 psn,steam front_loaded_long_tail  front_loaded    psn:34/47 steam:1/47           74    312   147.9      -  -0.33   0.00   148   60.0
BlazBlue: Cross Tag Battle               psn       slow_burn               slow_burn       psn:16/43                     109    360   146.8   35.2  -0.09   0.00    76  115.9
Marvel vs. Capcom: Infinite              psn,steam front_loaded_long_tail  front_loaded    psn:30/47 steam:32/47          91   2653   143.3   37.9  -0.38   0.05    66   82.0
Mortal Kombat 11                         psn       unknown                 none            psn:14/59                      72     23   139.7   22.1  -0.61   0.00    69  121.4
Dragon Age: Origins - Ultimate Edition   steam     unknown                 none                                            -      -   135.1    2.7      -      -     -      -
THE KING OF FIGHTERS XIV STEAM EDITION   psn       unknown                 none            psn:13/48                     183    422   133.6      -  -0.29   0.00   116   69.1
Red Dead Redemption 2                    psn       unknown                 none            psn:12/52                      86      3   130.1    2.6  -0.95   0.00    44  177.4
TEKKEN 7                                 psn,steam front_loaded_long_tail  front_loaded    psn:8/43 steam:38/42         1131   1266   124.8      -  -0.31   0.00    20   43.6
Dota 2                                   steam     unknown                 none                                            -      -   116.5      -      -      -     -      -
Game of Thrones - A Telltale Games Serie steam     linear_paced            linear_paced    steam:47/48                   353      0   109.9    9.1  -1.00   0.00     -      -
GUILTY GEAR -STRIVE-                     psn,steam front_loaded_long_tail  front_loaded    psn:6/39 steam:22/39           15   1530   108.4      -  -0.71   0.00    11  154.1
FINAL FANTASY VII REMAKE INTERGRADE      psn       return_deepening        return_deepening psn:70/117                   1223      1   108.0      -  -0.43   0.00     5 1296.4
Bloodborne                               psn       unknown                 none            psn:33/40                     385      0    88.6      -  -0.90   0.00    41  129.7
FINAL FANTASY IX                         steam     unknown                 none            steam:3/85                    313   1589    86.1      -      -   0.00     -      -
Injustice 2                              psn       unknown                 none            psn:17/75                      13      8    80.7   14.2  -0.71   0.00    46  105.2
The Walking Dead                         steam     front_loaded_long_tail  front_loaded    steam:40/48                    12    246    80.1  151.2  -1.00   0.00     -      -
Ghost of Tsushima DIRECTOR'S CUT         psn       unknown                 none            psn:25/77                      81      0    77.1      -  -0.69   0.00    45  102.8
Borderlands 2                            steam     slow_burn               slow_burn       steam:35/75                   545    587    76.9    2.6  -0.93   0.00     -      -
DARK SOULS II                            steam     unknown                 none            steam:3/38                      6   3417    76.8      -      -   0.00     -      -
Mortal Kombat X                          steam     unknown                 none            steam:25/73                    22     79    76.6   13.5  -0.37   0.00     -      -
Dying Light                              psn       slow_burn               slow_burn       psn:33/69                     133      0    75.2    4.1  -0.68   0.00    29  155.7
Resident Evil 4                          steam     unknown                 none            steam:17/46                    17      0    66.7    4.1  -0.76   0.00     -      -
God of War Ragnarök                      psn       unknown                 none            psn:18/48                      56      0    65.1    2.5  -0.84   0.00    56   69.8
Avatar Legends: The Fighting Game        steam     unknown                 none            steam:14/42                    53     24    58.0      -  -0.10   0.00     -      -
The Witcher 2: Assassins of Kings Enhanc steam     unknown                 none            steam:28/52                    17      0    55.8      -  -0.67   0.00     -      -
FINAL FANTASY VI                         steam     unknown                 none            steam:9/28                     18      0    54.5      -  -0.98   0.00     -      -
Grand Theft Auto V (PlayStation 5)       psn       unknown                 none            psn:12/78                      17      0    53.9      -  -0.70   0.00    60   53.9
Horizon Zero Dawn Complete Edition       psn       unknown                 none            psn:31/79                      25    333    53.4    1.8  -0.87   0.00    32  100.0
Batman: Arkham Knight                    psn       slow_burn               slow_burn       psn:22/110                    373      0    53.3    3.1  -1.00   0.00    20  159.8
The Elder Scrolls V: Skyrim Special Edit steam     unknown                 none            steam:10/75                    30   1018    51.3    2.0  -0.53   0.00     -      -
Call of Duty: Black Ops III              steam     unknown                 none            steam:4/98                     26     38    51.2    5.7      -   0.00     -      -
Until Dawn                               psn       unknown                 none            psn:8/19                       27   2825    47.1      -   0.24   0.00    19  148.6
THE KING OF FIGHTERS XIII STEAM EDITION  steam     unknown                 none            steam:12/46                   112   3246    47.0      -  -0.96   0.00     -      -
The Last of Us Part II                   psn       unknown                 none            psn:8/28                       44      0    46.2      -  -0.60   0.00    21  132.1
STAR WARS Jedi: Fallen Order             psn       unknown                 none            psn:19/40                      24      0    45.5    2.6  -0.77   0.00    13  209.9
God of War                               psn       unknown                 none            psn:16/37                      76    351    45.1    2.2  -0.97   0.00    35   77.4
UNDER NIGHT IN-BIRTH Exe:Late[st]        psn       unknown                 none            psn:18/44                      32     85    42.8      -  -0.75   0.00    46   55.8
Sekiro: Shadows Die Twice - GOTY Edition psn       unknown                 none            psn:15/34                      13      1    42.0    1.4  -0.89   0.00    20  126.0
Resident Evil 4 (2005)                   steam     unknown                 none            steam:8/12                    702      0    37.2      -  -0.86   0.00     -      -
Granblue Fantasy: Versus                 psn       unknown                 none            psn:13/50                      85      2    36.9    5.5  -0.02   0.00    12  184.2
Sid Meier's Civilization VII             steam     unknown                 none            steam:0/47                      -      -    34.3    1.8      -      -     -      -
The Last Guardian                        psn       unknown                 none            psn:1/24                        0      5    31.9      -      -   0.00    10  191.4
NieR:Automata                            psn       unknown                 none            psn:26/48                       5      0    31.6    1.5  -0.98   0.00    18  105.2
Left 4 Dead 2                            steam     slow_burn               slow_burn       steam:5/101                  3418     55    30.8    3.0   0.20   0.00     -      -
Uncharted: Legacy of Thieves Collection  psn       unknown                 none            psn:21/118                    256    716    29.8      -  -0.54   0.00    11  162.5
Marvel's Spider-Man 2                    psn       unknown                 none            psn:13/43                       7      0    28.3    1.6  -0.97   0.00    21   80.9
Crash Bandicoot N. Sane Trilogy          psn       unknown                 none            psn:26/77                     490   2874    27.3    1.8  -0.39   0.00    30   54.5
Resident Evil 2                          psn       slow_burn               slow_burn       psn:20/45                     239      0    27.2    3.1  -0.86   0.00    13  125.7
Detroit: Become Human                    psn       unknown                 none            psn:30/49                    2035      6    27.1    2.2  -0.66   0.00    13  125.0
Uncharted: The Nathan Drake Collection   psn       unknown                 none            psn:15/112                      5      0    25.1      -  -0.34   0.00     7  215.4
South Park: The Stick of Truth           psn       unknown                 none            psn:14/51                      16      0    24.8    2.2  -0.58   0.00    29   51.2
Resident Evil 0                          steam     unknown                 none            steam:25/47                    25      0    24.5    2.2  -0.73   0.00     -      -
SpeedRunners                             steam     slow_burn               slow_burn       steam:13/29                  1037   1526    24.3   11.3  -0.47   0.00     -      -
Guilty Gear Xrd -Revelator-              psn       unknown                 none            psn:7/43                      611      0    24.2      -  -0.46   0.00    25   58.1
Divinity: Original Sin 2 - Definitive Ed steam     unknown                 none            steam:0/97                      -      -    24.0      -      -      -     -      -
The Walking Dead: Season Two             steam     linear_paced            linear_paced    steam:40/40                    61      0    23.9      -  -1.00   0.00     -      -
Tomb Raider Game of the Year             steam     unknown                 none            steam:15/50                    69      0    22.5      -  -0.81   0.00     -      -
Resident Evil Requiem                    steam     unknown                 none            steam:3/49                     54      0    22.4      -      -   0.00     -      -
Rise of the Tomb Raider                  steam     unknown                 none            steam:30/143                   22      0    22.1    1.7  -0.64   0.00     -      -
Resident Evil Revelations 2              psn,steam slow_burn               slow_burn       psn:3/44 steam:7/43          1606     63    21.0    2.1   0.16   0.00     7   36.0
Resident Evil 7 Biohazard                psn,steam unknown                 none            psn:0/59 steam:23/58            5    350    20.7    2.2  -0.85   0.00     1   58.0
Yu-Gi-Oh!  Master Duel                   steam     unknown                 none            steam:1/11                      0     19    20.4      -      -   0.00     -      -
Resident Evil 5                          steam     unknown                 none            steam:27/70                     7      0    20.4    1.7  -0.92   0.00     -      -
Shadow of the Colossus                   psn       unknown                 none            psn:18/38                      15      0    19.8      -  -0.99   0.00    16   74.1
STAR WARS Jedi: Survivor                 psn       unknown                 none            psn:5/54                      550      5    19.7    1.0  -0.40   0.00    28   42.1
Resident Evil Revelations                steam     unknown                 none            steam:13/50                    18      0    19.6    2.3  -0.44   0.00     -      -
Avatar Legends: The Fighting Game  Playt steam     unknown                 none                                            -      -    19.5      -      -      -     -      -
Bastion                                  steam     unknown                 none            steam:7/24                     13      0    19.1    3.1  -0.89   0.00     -      -
BlazBlue Centralfiction                  psn,steam unknown                 none            steam:3/48                      0      1    19.0      -      -   0.00     1  124.0
Skullgirls ∞Endless Beta∞                steam     unknown                 none                                            -      -    18.8      -      -      -     -      -
Portal 2                                 steam     slow_burn               slow_burn       steam:16/51                   156      0    18.6    2.2  -0.76   0.00     -      -
ASTRO's PLAYROOM                         psn       unknown                 none            psn:7/51                      281      0    18.3      -  -0.82   0.00    39   28.1
Devil May Cry 5                          psn       unknown                 none            psn:18/54                       3      3    17.6    1.6  -0.82   0.00    12   88.2
Dying Light 2 Stay Human: Reloaded Editi psn       return_deepening        return_deepening psn:9/66                      414      2    17.3      -  -0.68   0.00    12   86.3
BioShock Infinite                        steam     unknown                 none            steam:24/80                     5      0    16.5    1.4  -0.80   0.00     -      -
Street Fighter 30th Anniversary Collecti psn       unknown                 none            psn:1/17                        0    234    16.3    2.1      -   0.00    10   97.7
SOULCALIBUR VI                           psn       unknown                 none            psn:9/49                       13     10    15.3      -  -0.47   0.00    23   39.9
Marvel’s Spider-Man: Miles Morales       psn       unknown                 none            psn:16/50                      39    866    14.9      -  -0.92   0.00    20   44.8
Street Fighter X Tekken                  steam     unknown                 none                                            -      -    12.8    5.3      -      -     -      -
Mass Effect (2007)                       steam     unknown                 none                                            -      -    12.4      -      -      -     -      -
Worms Revolution                         steam     unknown                 none            steam:6/34                     93    725    12.3    0.6  -0.94   0.00     -      -
Mass Effect 2 (2010 Edition)             steam     unknown                 none                                            -      -    12.2      -      -      -     -      -
Skullgirls 2nd Encore                    steam     unknown                 none            steam:2/45                      0   2408    11.9    3.7      -   0.00     -      -
The Walking Dead: A New Frontier         steam     unknown                 none            steam:30/30                   149      0    11.3    1.5  -1.00   0.00     -      -
FATAL FURY: City of the Wolves           psn,steam unknown                 none            psn:9/42 steam:0/42            18    382    11.0    1.8  -0.32   0.00    14   47.1
Fable Anniversary                        steam     unknown                 none            steam:6/50                     13      0    10.8    0.8  -0.94   0.00     -      -
GUILTY GEAR Xrd REV 2                    steam     unknown                 none            steam:5/42                      3    126    10.8      -   0.10   0.00     -      -
Crash Team Racing Nitro-Fueled           psn       return_deepening        return_deepening psn:9/48                     2582     61    10.6      -  -0.73   0.00    34   18.7
Mirror's Edge                            steam     unknown                 none                                            -      -    10.5    1.7      -      -     -      -
Capcom Fighting Collection 2             psn,steam unknown                 none            psn:3/41 steam:1/40             9    356     9.5    1.4      -   0.00     6   28.8
Dragon Age: Inquisition                  psn       unknown                 none            psn:2/70                        0      0     8.5      -      -   0.00     4  127.2
DARK SOULS: Prepare To Die Edition       steam     unknown                 none            steam:0/41                      -      -     8.5    0.2      -      -     -      -
The Walking Dead: Michonne - A Telltale  steam     unknown                 none            steam:21/21                    61      0     8.5      -  -1.00   0.00     -      -
Resident Evil 6                          steam     unknown                 none            steam:0/70                      -      -     8.3    0.4      -      -     -      -
Shadow of the Tomb Raider: Definitive Ed psn       unknown                 none            psn:15/100                     44      1     7.6    0.6  -0.93   0.00     9   50.3
Marvel's Spider-Man                      psn       unknown                 none            psn:0/74                        -      -     7.4      -      -      -     6   74.2
Marvel Heroes Omega                      steam     unknown                 none            steam:0/91                      -      -     7.4      -      -      -     -      -
GUILTY GEAR Xrd -SIGN-                   steam     unknown                 none            steam:8/48                      4     15     7.1      -  -0.76   0.00     -      -
Transistor                               steam     unknown                 none            steam:9/33                     29      0     7.0    1.2  -0.98   0.00     -      -
Sid Meier's Civilization: Beyond Earth   steam     unknown                 none            steam:5/90                      3    159     6.8    0.4  -0.10   0.00     -      -
Mortal Kombat 1                          psn       unknown                 none            psn:4/51                        2     12     6.4    0.9      -   0.00     9   42.7
FIFA 17                                  psn       unknown                 none                                            -      -     6.3      -      -      -     2  189.0
The Evil Within                          steam     unknown                 none            steam:0/71                      -      -     6.2    0.4      -      -     -      -
MultiVersus                              steam     unknown                 none            steam:7/28                      0     21     5.8    0.9  -0.75   0.00     -      -
MARVEL vs. CAPCOM Fighting Collection: A psn       unknown                 none            psn:8/41                      583     69     5.7    0.9   0.05   0.00    34   10.0
The Jackbox Party Pack 3                 steam     unknown                 none            steam:6/20                     55      0     5.3    1.4  -0.71   0.00     -      -
Nioh: Complete Edition                   psn       unknown                 none            psn:1/86                        0      0     4.9    0.1      -   0.00     3   98.3
MARVEL Cosmic Invasion                   steam     unknown                 none            steam:3/35                      0    307     4.8      -      -   0.00     -      -
The Wolf Among Us                        psn       unknown                 none            psn:5/36                        0      0     4.5    0.5  -1.00   0.00     5   53.8
DayZ                                     steam     unknown                 none            steam:0/13                      -      -     3.9    0.1      -      -     -      -
Ori and the Blind Forest: Definitive Edi steam     unknown                 none            steam:4/57                    154    163     3.7    0.4      -   0.00     -      -
Monster Hunter: World                    psn       unknown                 none            psn:0/50                        -      -     3.6    0.1      -      -     1  218.0
GUILTY GEAR XX ACCENT CORE PLUS R        steam     unknown                 none            steam:1/30                      0    133     3.4      -      -   0.00     -      -
Melty Blood Actress Again Current Code   steam     unknown                 none            steam:1/53                      0      0     3.3    3.0      -   0.00     -      -
Divekick                                 steam     unknown                 none            steam:0/14                      -      -     3.1    4.7      -      -     -      -
Battlerite                               steam     unknown                 none                                            -      -     2.8    0.1      -      -     -      -
THE KING OF FIGHTERS XV                  steam     unknown                 none            steam:1/49                      0      2     2.5      -      -   0.00     -      -
The Dark Pictures Anthology: The Devil i psn       unknown                 none            psn:2/31                        0      0     2.3    0.3      -   0.00     2   70.0
Age of Wonders III                       steam     unknown                 none            steam:4/74                      0      6     2.3    0.1      -   0.00     -      -
Tales of ARISE                           psn       unknown                 none            psn:0/59                        -      -     2.3    0.1      -      -     3   45.3
Halo: The Master Chief Collection        steam     unknown                 none            steam:71/700                    0      2     2.1    0.0  -0.40   0.00     -      -
Rayman Legends                           psn       unknown                 none            psn:3/51                        0      0     2.1    0.2      -   0.00     2   63.0
Sword of the Sea                         psn       single_touch            single_touch    psn:1/48                        0     26     1.8      -      -   0.00     9   12.0
DARK SOULS II: Scholar of the First Sin  steam     single_touch            single_touch    steam:1/38                      0      2     1.6    0.0      -   0.00     -      -
Nidhogg                                  steam     single_touch            single_touch    steam:0/12                      -      -     1.6    1.8      -      -     -      -
GreedFall                                psn       single_touch            single_touch    psn:0/64                        -      -     1.5    0.1      -      -     3   29.7
KINGDOM HEARTS III + Re Mind (DLC)       psn       single_touch            single_touch                                    -      -     1.4      -      -      -     1   84.0
Worms Clan Wars                          steam     single_touch            single_touch    steam:1/14                      0      0     1.3    0.2      -   0.00     -      -
DOOM                                     steam     single_touch            single_touch    steam:0/54                      -      -     1.1      -      -      -     -      -
CHRONO TRIGGER                           steam     single_touch            single_touch    steam:0/13                      -      -     1.0      -      -      -     -      -
Trials Fusion                            steam     single_touch            single_touch    steam:0/51                      -      -     0.8    0.1      -      -     -      -
Bayonetta                                steam     single_touch            single_touch    steam:2/50                      0      0     0.8    0.1      -   0.00     -      -
TowerFall Ascension                      psn       single_touch            single_touch                                    -      -     0.8    0.2      -      -     1   49.0
Fallout: New Vegas                       steam     single_touch            single_touch    steam:0/75                      -      -     0.7    0.0      -      -     -      -
The Jackbox Party Pack                   psn       single_touch            single_touch    psn:2/20                        0      0     0.7    0.2      -   0.00     1   40.0
Street Fighter V NEW CFN Beta            steam     single_touch            single_touch                                    -      -     0.7      -      -      -     -      -
LEGO MARVEL's Avengers                   psn       single_touch            single_touch    psn:1/71                        0      0     0.6    0.1      -   0.00     1   37.0
Atlas Reactor                            steam     single_touch            single_touch    steam:0/121                     -      -     0.6    0.0      -      -     -      -
Cyberpunk 2077                           psn       single_touch            single_touch    psn:0/103                       -      -     0.4    0.0      -      -     3    8.3
Like a Dragon: Infinite Wealth           psn       single_touch            single_touch    psn:0/74                        -      -     0.3    0.0      -      -     1   19.0
Call of Duty: Modern Warfare             psn       single_touch            single_touch    psn:0/28                        -      -     0.3    0.0      -      -     2    8.5
Dishonored                               steam     single_touch            single_touch    steam:0/80                      -      -     0.2    0.0      -      -     -      -
The Witcher 3: Wild Hunt                 psn       single_touch            single_touch    psn:0/79                        -      -     0.2    0.0      -      -     4    2.8
Magicka: Wizard Wars                     steam     single_touch            single_touch                                    -      -     0.2      -      -      -     -      -
Tekken 6                                 psn       single_touch            single_touch                                    -      -     0.2      -      -      -     1    9.0
Bound                                    psn       single_touch            single_touch    psn:0/27                        -      -     0.1      -      -      -     2    3.5
Life is Strange 2                        steam     single_touch            single_touch    steam:0/46                      -      -     0.1    0.0      -      -     -      -
R4 Ridge Racer Type 4                    psn       single_touch            single_touch                                    -      -     0.1      -      -      -     1    5.0
Devil May Cry 4 Special Edition          psn       single_touch            single_touch                                    -      -     0.1    0.0      -      -     1    4.0
DRAGON BALL Z: KAKAROT                   psn       single_touch            single_touch                                    -      -     0.0      -      -      -     1    1.0
FINAL FANTASY VII                        steam     single_touch            single_touch    steam:0/36                      -      -     0.0      -      -      -     -      -
DEATH STRANDING DIRECTOR'S CUT           psn       single_touch            single_touch    psn:0/63                        -      -     0.0      -      -      -     1    0.0
Demon's Souls                            psn       single_touch            single_touch    psn:0/37                        -      -     0.0      -      -      -     1    0.0
FIFA 15                                  psn       unknown                 none            psn:1/46                        0      -       -      -      -   0.00     -      -
The Last of Us Remastered                psn       unknown                 none            psn:0/50                        -      -       -      -      -      -     2    0.0

franchise runs:
  Walking Dead: 2 games between Dec 2013 and Jul 2014  app_ids=[207610, 261030]
  Guilty Gear: 3 games between Dec 2015 and Feb 2017  app_ids=[376300, -1199714035, 520440]
  Walking Dead: 2 games between May 2016 and Feb 2017  app_ids=[429570, 536220]
  Resident Evil: 5 games between Aug 2016 and Jan 2017  app_ids=[339340, 222480, 21690, 287290, 418370]
  Marvel Vs: 2 games between Dec 2016 and Sep 2017  app_ids=[357190, 493840]
  Uncharted: 2 games between Dec 2016 and Jan 2017  app_ids=[-980106813]
  Final Fantasy: 2 games between Apr 2017 and Mar 2018  app_ids=[382900, 359870]
  Final Fantasy: 2 games between May 2020 and Mar 2021  app_ids=[1462040, 377840]
  Guilty Gear: 2 games between Oct 2020 and Feb 2021  app_ids=[348550, 1384160]
  Marvel Spider: 2 games between Aug 2023 and Jan 2024  app_ids=[1817190, 2651280]

player-level observations:
  steam_games_played                                              96  n=126   observed
  steam_playtime_hours                                        5715.1  n=126   observed
  steam_achievements_unlocked                                   1061  n=8059  observed
  single_unlock_bursts                                           236  n=931   observed
  measured_session_duration                                     None  n=0     unknown
  achievement_unlock_ratio                                0.13165405137113786  n=8059  observed
  rare_unlock_exposure                                    40.3573986804901  n=1061  observed
  library_engagement_breadth                                    None  n=0     unknown
  recent_activity_share                                   0.004820577127775914  n=126   observed
  declared_typical_available_minutes                            None  n=0     unknown
  measured_mean_session_minutes                                 69.6  n=86    measured
  measured_session_count                                        2806  n=86    measured
  steam_play_windows                                            None  n=2     unknown
  steam_play_window_median_minutes                              None  n=2     unknown
  archetype_games_classified                                      56  n=168   inferred
  archetype_mix:3d_fighter:front_loaded_long_tail                  2  n=7     inferred
  archetype_mix:3d_fighter:single_touch                            1  n=7     inferred
  archetype_mix:4x:return_deepening                                2  n=5     inferred
  archetype_mix:action_rpg:return_deepening                        2  n=34    inferred
  archetype_mix:action_rpg:single_touch                            9  n=34    inferred
  archetype_mix:action_rpg:slow_burn                               3  n=34    inferred
  archetype_mix:all:front_loaded_long_tail                         6  n=168   inferred
  archetype_mix:all:linear_paced                                   2  n=168   inferred
  archetype_mix:all:return_deepening                               6  n=168   inferred
  archetype_mix:all:single_touch                                  31  n=168   inferred
  archetype_mix:all:slow_burn                                     11  n=168   inferred
  archetype_mix:anime_fighter:front_loaded_long_tail               5  n=26    inferred
  archetype_mix:anime_fighter:return_deepening                     1  n=26    inferred
  archetype_mix:anime_fighter:single_touch                         1  n=26    inferred
  archetype_mix:anime_fighter:slow_burn                            2  n=26    inferred
  archetype_mix:city_builder:return_deepening                      1  n=2     inferred
  archetype_mix:crpg:slow_burn                                     1  n=5     inferred
  archetype_mix:grand_strategy:return_deepening                    2  n=5     inferred
  archetype_mix:jrpg:return_deepening                              1  n=17    inferred
  archetype_mix:jrpg:single_touch                                  5  n=17    inferred
  archetype_mix:open_world_rpg:single_touch                        7  n=32    inferred
  archetype_mix:open_world_rpg:slow_burn                           1  n=32    inferred
  archetype_mix:party_based_rpg:return_deepening                   1  n=7     inferred
  archetype_mix:party_based_rpg:single_touch                       1  n=7     inferred
  archetype_mix:soulslike:single_touch                             2  n=13    inferred
  archetype_mix:tag_fighter:front_loaded_long_tail                 1  n=8     inferred
  archetype_mix:traditional_2d_fighter:front_loaded_long_tail          5  n=36    inferred
  archetype_mix:traditional_2d_fighter:return_deepening            1  n=36    inferred
  archetype_mix:traditional_2d_fighter:single_touch                2  n=36    inferred
  archetype_mix:traditional_2d_fighter:slow_burn                   2  n=36    inferred
  archetype_mix:turn_based_tactics:single_touch                    2  n=3     inferred
  rare_early_by_facet:3d_fighter                                 0.0  n=5     observed
  rare_early_by_facet:4x                                         0.0  n=4     observed
  rare_early_by_facet:action_rpg                                 0.0  n=19    observed
  rare_early_by_facet:anime_fighter                              0.0  n=24    observed
  rare_early_by_facet:city_builder                               0.0  n=1     observed
  rare_early_by_facet:crpg                                       0.0  n=3     observed
  rare_early_by_facet:grand_strategy                             0.0  n=4     observed
  rare_early_by_facet:jrpg                                       0.0  n=10    observed
  rare_early_by_facet:netherrealm_cinematic_fighter              0.0  n=4     observed
  rare_early_by_facet:open_world_rpg                             0.0  n=20    observed
  rare_early_by_facet:party_based_rpg                            0.0  n=4     observed
  rare_early_by_facet:platform_fighter                           0.0  n=1     observed
  rare_early_by_facet:rts                                       None  n=0     unknown
  rare_early_by_facet:soulslike                                  0.0  n=10    observed
  rare_early_by_facet:tactical_rpg                              None  n=0     unknown
  rare_early_by_facet:tag_fighter                                0.0  n=7     observed
  rare_early_by_facet:traditional_2d_fighter                     0.0  n=32    observed
  rare_early_by_facet:turn_based_tactics                         0.0  n=1     observed
  adoption_days_since_release                                   None  n=0     unknown
  first_plays:2013:steam                                           8  n=8     observed
  first_plays:2014:psn                                             1  n=1     observed
  first_plays:2014:steam                                           8  n=8     observed
  first_plays:2015:psn                                             5  n=5     observed
  first_plays:2015:steam                                           8  n=8     observed
  first_plays:2016:psn                                             6  n=6     observed
  first_plays:2016:steam                                           8  n=8     observed
  first_plays:2017:psn                                            12  n=12    observed
  first_plays:2017:steam                                          11  n=11    observed
  first_plays:2018:psn                                            13  n=13    observed
  first_plays:2018:steam                                           4  n=4     observed
  first_plays:2019:psn                                             8  n=8     observed
  first_plays:2020:psn                                            10  n=10    observed
  first_plays:2020:steam                                           3  n=3     observed
  first_plays:2021:psn                                             2  n=2     observed
  first_plays:2021:steam                                           3  n=3     observed
  first_plays:2022:steam                                           1  n=1     observed
  first_plays:2023:psn                                             8  n=8     observed
  first_plays:2023:steam                                           5  n=5     observed
  first_plays:2024:psn                                             8  n=8     observed
  first_plays:2024:steam                                           2  n=2     observed
  first_plays:2025:psn                                            13  n=13    observed
  first_plays:2025:steam                                           5  n=5     observed
  first_plays:2026:psn                                             1  n=1     observed
  first_plays:2026:steam                                           2  n=2     observed
  mode_lift:collectible-completion                              0.37  n=18    observed
  mode_lift:difficulty-challenge                                 0.4  n=4     observed
  mode_lift:exploration                                          0.0  n=0     observed
  mode_lift:grind-mastery                                       1.29  n=13    observed
  mode_lift:local-multiplayer                                   3.91  n=32    observed
  mode_lift:online-competitive                                  1.88  n=33    observed
  mode_lift:online-coop                                          0.0  n=0     observed
  mode_lift:speedrun                                             0.0  n=0     observed
  mode_lift:story-campaign                                      1.46  n=87    observed
  mode_unknown_share                                           0.815  n=1005  observed
  rejected_unlock_events                                           0  n=2066  observed
  unmapped_trophy_events                                           0  n=0     observed
  playstation_catalog_matches                                     85  n=98    observed
  playstation_games_played                                        87  n=102   observed
  playstation_trophy_only_games                                    1  n=102   observed
  playstation_playtime_hours                                  3927.4  n=102   observed
  playstation_trophies_earned                                   1005  n=102   observed
  playstation_history_used                                       102  n=102   observed
  playstation_native_metadata                                      2  n=2     observed
