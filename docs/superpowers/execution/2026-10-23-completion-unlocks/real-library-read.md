# Completion unlocks: real-library read (2026-10-23)

Output of the pure completion rule (`backend/src/hyperion/profile/completion.py`) over the
owner's exported PlayStation, Xbox and Steam unlock records, joined to the catalog through
the same connected-history projection the ranking inputs use. Read-only; no DB writes.
Rerun against the live database with `backend/scripts/preview_completions.py --steam-id <id>`.

Every "record" below is the platform's own text for the unlock the rule accepted. Nothing is
inferred from playtime, inactivity or HLTB. Steam rows carried no name/description yet (the
0021 columns fill on the first achievement sync after deploy), so Steam contributes only
complete unlock sets here.

```text
Steam unlock text: 0 of 1061 achieved rows carry a name/description (0 means no achievement sync has run since migration 0021).

catalog games with a completion record: 14
   app_id  library  game                                        record
  1222140  history  Detroit: Become Human                       Finished on PlayStation: trophy "THIS IS MY STORY" (Finish the game once), unlocked 2018-06-21.
   601150  history  Devil May Cry 5                             Finished on PlayStation: trophy "Showtime!" (Complete the game on Devil Hunter mode.), unlocked 2019-03-11.
   239140  history  Dying Light                                 Finished on PlayStation: trophy "Bittersweet" (Complete the game), unlocked 2020-11-26.
  1097840  history  Gears 5                                     Finished on Xbox: achievement "Discovered the True Threat to Sera" (Completed all Acts of the Campaign (Any difficulty)), unlocked 2021-12-25.
-402659116  history  Grand Theft Auto V (PlayStation 5)          Finished on PlayStation: trophy "To Live or Die in Los Santos" (Completed the final mission.), unlocked 2025-03-21.
   976730  steam    Halo: The Master Chief Collection           Finished on Xbox: achievement "Warrior" (Halo 2: Complete every level of the game on Normal difficulty.), unlocked 2014-11-23.
  2651280  history  Marvel's Spider-Man 2                       Finished on PlayStation: trophy "Heal the World" (Finish the main story), unlocked 2024-01-24.
   524220  history  NieR:Automata                               Finished on PlayStation: trophy "One Battle Ends" (Achieve ending A.), unlocked 2017-05-01.
-472891204  history  Persona 5                                   Finished on PlayStation: trophy "A New Journey" (See the ending.), unlocked 2018-01-22.
-548161354  history  Shadow of the Colossus                      Finished on PlayStation: trophy "Bearer of the Curse" (Complete the Game on any Difficulty), unlocked 2018-02-26.
  1172380  history  STAR WARS Jedi: Fallen Order                Finished on PlayStation: trophy "Trust Only In The Force" (Complete the story), unlocked 2020-05-04.
   536220  steam    The Walking Dead: A New Frontier            Every achievement unlocked on Steam (30 of 30), last 2017-07-02.
   429570  steam    The Walking Dead: Michonne - A Telltale Mi  Every achievement unlocked on Steam (21 of 21), last 2016-07-02.
   261030  steam    The Walking Dead: Season Two                Every achievement unlocked on Steam (40 of 40), last 2014-09-07.

native titles with a completion record but no catalog join: 12
  Dash of Destruction                         Every achievement unlocked on Xbox (12 of 12).
  Fable II                                    Every achievement unlocked on Xbox (66 of 66).
  GALAGA                                      Every achievement unlocked on Xbox (12 of 12).
  Halo 3                                      Every achievement unlocked on Xbox (79 of 79).
  Halo 3: ODST                                Every achievement unlocked on Xbox (47 of 47).
  Halo: CE Anniversary                        Every achievement unlocked on Xbox (44 of 44).
  MARVEL VS. CAPCOM 3                         Every achievement unlocked on Xbox (47 of 47).
  Modern Warfare® 2                           Every achievement unlocked on Xbox (50 of 50).
  NBA STREET Homecourt                        Every achievement unlocked on Xbox (16 of 16).
  SuperStreetFighter2THD                      Every achievement unlocked on Xbox (12 of 12).
  TEKKEN 6                                    Every achievement unlocked on Xbox (50 of 50).
  Uncharted: The Lost Legacy™                 Finished on PlayStation: trophy "Legacy Found! " (Complete the Game), unlocked 2017-09-18.

history joins: 124 catalog games, 79 native titles; platform signals: steam=3 playstation=10 xbox=13
```

## What this changes in the report

With `library` scope these 14 games leave the eligible candidate set under the exclusion code
`observed_completed`, counted in the saved run's `exclusions_summary`; the excluded trace cites
the record as a `completion_unlock` evidence ref. Halo: The Master Chief Collection is the
cross-platform case the rule exists for: owned on Steam, finished on Xbox in 2014. A reported
game state (`playing`, `paused`, `dropped`, `unplayed`) on any of them restores eligibility.

## Records the rule rejected on purpose

The same evidence contains "Completed the Prologue and watched opening credits" (Gears of War
4) and "Clear main quest chapter 1 of RPG mode"; both match a finish verb but are rejected by
the prologue/opening and numbered-chapter negatives. The 11 Xbox 360 full sets (Halo 3, Fable
II, Tekken 6, ...) are complete records but reach no catalog game, so they cannot affect
ranking until those titles have a catalog identity.
