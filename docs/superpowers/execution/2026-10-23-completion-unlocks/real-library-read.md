# Completion unlocks: real-library read (2026-10-26, after the first synced pass)

Output of the pure completion rule (`backend/src/hyperion/profile/completion.py`, policy
`evidence-v1.5.1-completion-unlocks`) over the owner's live PlayStation, Xbox and Steam
unlock records, read inside the private api container with
`backend/scripts/preview_completions.py --steam-id <id>`. Read-only; no DB writes.

By this read every Steam achieved row carried its name and description (migration 0021 plus
one achievement sync) and every Xbox 360 title's Achieved count equalled its history summary
(PR #27's earned-state import, 104 of 104 titles). Every "record" below is the platform's own
text for the unlock the rule accepted; nothing is inferred from playtime, inactivity or HLTB.

An earlier read the same day, under `evidence-v1.5`, accepted three records this rule now
rejects: "Acquire 1000 credits in one month" (XCOM: Enemy Unknown, in-game currency),
"Complete Story Mode chapter \"Rescue Mission.\"" (Marvel vs. Capcom: Infinite, one chapter)
and "Complete Story Mode 50%" (Mortal Kombat, whose real completion record below is
"Complete Story Mode 100%").

```text
Steam unlock text: 1061 of 1061 achieved rows carry a name/description (0 means no achievement sync has run since migration 0021).

catalog games with a completion record: 26
   app_id  library  game                                        record
   107100  steam    Bastion                                     Finished on Steam: achievement "The End" (Complete the story), unlocked 2017-02-26.
  1222140  history  Detroit: Become Human                       Finished on PlayStation: trophy "THIS IS MY STORY" (Finish the game once), unlocked 2018-06-21.
    45700  history  Devil May Cry 4                             Finished on Xbox: achievement "Done and Done" (Clear all missions in Devil Hunter Mode.), unlocked 2012-08-17.
   601150  history  Devil May Cry 5                             Finished on PlayStation: trophy "Showtime!" (Complete the game on Devil Hunter mode.), unlocked 2019-03-11.
   239140  history  Dying Light                                 Finished on PlayStation: trophy "Bittersweet" (Complete the game), unlocked 2020-11-26.
  1097840  history  Gears 5                                     Finished on Xbox: achievement "Discovered the True Threat to Sera" (Completed all Acts of the Campaign (Any difficulty)), unlocked 2021-12-25.
-402659116  history  Grand Theft Auto V (PlayStation 5)          Finished on PlayStation: trophy "To Live or Die in Los Santos" (Completed the final mission.), unlocked 2025-03-21.
   976730  steam    Halo: The Master Chief Collection           Finished on Steam: achievement "Warrior" (Halo 2: Complete every level of the game on Normal difficulty.), unlocked 2020-07-16.
                                                                 Finished on Xbox: achievement "Warrior" (Halo 2: Complete every level of the game on Normal difficulty.), unlocked 2014-11-23.
  2651280  history  Marvel's Spider-Man 2                       Finished on PlayStation: trophy "Heal the World" (Finish the main story), unlocked 2024-01-24.
   524220  history  NieR:Automata                               Finished on PlayStation: trophy "One Battle Ends" (Achieve ending A.), unlocked 2017-05-01.
-472891204  history  Persona 5                                   Finished on PlayStation: trophy "A New Journey" (See the ending.), unlocked 2018-01-22.
    10150  history  Prototype                                   Finished on Xbox: achievement "Hard To Kill" (You've completed Story Mode without a single death.), unlocked 2009-07-02.
  2050650  steam    Resident Evil 4                             Finished on Steam: achievement "Promising Agent" (Complete the main story on Standard mode or higher.), unlocked 2023-11-08.
    21690  steam    Resident Evil 5                             Finished on Steam: achievement "Recruit" (Complete all chapters on Amateur.), unlocked 2016-10-30.
                                                                 Finished on Xbox: achievement "Recruit" (Complete all chapters on Amateur.), unlocked 2011-07-12.
   418370  steam    Resident Evil 7 Biohazard                   Finished on Steam: achievement "Just A Memory Now" (Get ending 2.), unlocked 2017-02-02.
   391220  steam    Rise of the Tomb Raider                     Finished on Steam: achievement "The Price of Truth" (Finish the game on any difficulty), unlocked 2017-04-26.
    97100  history  Section 8: Prejudice                        Finished on Xbox: achievement "Mission Accomplished 2.0" (Complete the Campaign on any difficulty), unlocked 2011-08-27.
-548161354  history  Shadow of the Colossus                      Finished on PlayStation: trophy "Bearer of the Curse" (Complete the Game on any Difficulty), unlocked 2018-02-26.
     8930  steam    Sid Meier's Civilization V                  Finished on Steam: achievement "Rising Sun" (Beat the game on any difficulty setting as Oda.), unlocked 2013-10-01.
  1172380  history  STAR WARS Jedi: Fallen Order                Finished on PlayStation: trophy "Trust Only In The Force" (Complete the story), unlocked 2020-05-04.
   536220  steam    The Walking Dead: A New Frontier            Every achievement unlocked on Steam (30 of 30), last 2017-07-02.
   429570  steam    The Walking Dead: Michonne - A Telltale Mi  Every achievement unlocked on Steam (21 of 21), last 2016-07-02.
   261030  steam    The Walking Dead: Season Two                Every achievement unlocked on Steam (40 of 40), last 2014-09-07.
    20920  steam    The Witcher 2: Assassins of Kings Enhanced  Finished on Steam: achievement "To Be Continued..." (Finish the game at any difficulty level.), unlocked 2015-06-20.
   203160  steam    Tomb Raider Game of the Year                Finished on Steam: achievement "A Survivor Is Born " (Complete the game. ), unlocked 2015-11-29.
   237930  steam    Transistor                                  Finished on Steam: achievement "Bye()" (Complete the story.), unlocked 2017-03-28.

native titles with a completion record but no catalog join: 28
  ARCANA HEART 3                              Finished on Xbox: achievement "Storybook Ending" (Finished Story Mode.), unlocked 2011-08-23.
  Call of Duty: WaW                           Finished on Xbox: achievement "War Hero" (Completed the game on any difficulty and won on all fronts.), unlocked 2008-12-21.
  Dash of Destruction                         Every achievement unlocked on Xbox (12 of 12), last 2009-02-21.
  DEAD OR ALIVE 4                             Finished on Xbox: achievement "Completed Story Mode" (Completed Story Mode once.), unlocked 2008-08-15.
  Fable II                                    Every achievement unlocked on Xbox (66 of 66), last 2010-01-05.
  GALAGA                                      Every achievement unlocked on Xbox (12 of 12).
  Gears of War                                Finished on Xbox: achievement "Mercenary" (Complete all acts on Casual Difficulty), unlocked 2008-08-18.
  Gears of War 2                              Finished on Xbox: achievement "Friends with Benefits" (Completed all acts in Co-op on any difficulty), unlocked 2010-05-24.
  Gears of War 3                              Finished on Xbox: achievement "My Fellow Gears" (Complete all Acts in Co-op on any difficulty.), unlocked 2011-09-21.
  GTA IV                                      Finished on Xbox: achievement "Liberty City Minute" (You finished the story in less than 30 hours.), unlocked 2010-08-30.
  Halo 3                                      Finished on Xbox: achievement "Campaign Complete:  Heroic" (Completed the Campaign on Heroic difficulty.), unlocked 2008-07-15.
  Halo 3: ODST                                Finished on Xbox: achievement "Campaign Complete: Normal" (Completed the Campaign on Normal difficulty.), unlocked 2009-09-25.
  Halo Wars                                   Finished on Xbox: achievement "OMG BFF FTW" (Completed entire Campaign in Co-op Mode), unlocked 2010-07-11.
  Halo: CE Anniversary                        Finished on Xbox: achievement "Birth of a Spartan" (Complete every level of the game on Normal difficulty.), unlocked 2012-06-22.
  Halo: Reach                                 Finished on Xbox: achievement "The Soldier We Needed You To Be" (Completed the Campaign on Normal difficulty.), unlocked 2010-09-17.
  MARVEL VS. CAPCOM 3                         Finished on Xbox: achievement "I Buy the Issues" (View one ending in Arcade mode.), unlocked 2011-02-18.
  Mass Effect 2                               Finished on Xbox: achievement "Insanity" (Complete the game on the "Insanity" difficulty level without changing the setting), unlocked 2010-11-18.
  Modern Warfare® 2                           Finished on Xbox: achievement "For the Record" (Complete the Single Player campaign on any difficulty.), unlocked 2010-03-07.
  Mortal Kombat                               Finished on Xbox: achievement "Back In Time..." (Complete Story Mode 100%), unlocked 2011-05-05.
  NBA STREET Homecourt                        Every achievement unlocked on Xbox (16 of 16), last 2008-07-28.
  PAC-MAN CE DX                               Finished on Xbox: achievement "All Maze Visuals" (Beat the game with every maze visual.), unlocked 2011-01-20.
  SOULCALIBUR V                               Finished on Xbox: achievement "Home is Faraway" (Story: cleared final episode.), unlocked 2012-02-03.
  Star Trek Legacy                            Finished on Xbox: achievement "Captain Archer Award" (You have completed all the missions in the Enterprise era.), unlocked 2008-09-27.
  SuperStreetFighter2THD                      Every achievement unlocked on Xbox (12 of 12), last 2009-02-21.
  TEKKEN 6                                    Every achievement unlocked on Xbox (50 of 50), last 2010-03-28.
  The Force Unleashed                         Finished on Xbox: achievement "Apprentice" (Complete Game - Apprentice difficulty.  Do not change the difficulty after the game has started.).
  TRANSFORMERS: FoC                           Finished on Xbox: achievement "The Battle is Far From Over!" (Complete Campaign - Easy), unlocked 2012-08-28.
  Uncharted: The Lost Legacy™                 Finished on PlayStation: trophy "Legacy Found! " (Complete the Game), unlocked 2017-09-18.
```

## What the saved runs did with it

Read through `recommendation_runs.repository.read_saved_content` on the owner's runs of
2026-10-26 (library scope, playstyle mode):

| run | policy | candidates | `observed_completed` | finished games among picks |
|---|---|---|---|---|
| 22:27 (owner refresh, twice) | evidence-v1.5 | 153 | 20 (incl. the two false positives above) | 0 |
| 22:32 (trusted-local preview) | evidence-v1.5.1 | 146 | 17 | 0 |

The 17 excluded in the 22:32 run: Shadow of the Colossus, Persona 5, Grand Theft Auto V
(PS5), Civilization V, Prototype, Devil May Cry 4, Section 8: Prejudice, Bastion, Tomb Raider
GOTY, Dying Light, Rise of the Tomb Raider, NieR:Automata, Devil May Cry 5, Halo: The Master
Chief Collection (cited on Steam and Xbox), Star Wars Jedi: Fallen Order, Detroit: Become
Human, Resident Evil 4. Gears 5 carries a record but was not among that run's retrieved
candidates, so there was nothing to exclude. Discovery-scope runs exclude nothing on this
basis, as expected: a finished game is owned or in connected history, never a discovery.

Each excluded trace cites its record as a `completion_unlock` evidence ref (platform, basis,
achievement name and text, unlock date). The exclusion happens only while the game's reported
state is unknown; any state the player reports restores eligibility.
