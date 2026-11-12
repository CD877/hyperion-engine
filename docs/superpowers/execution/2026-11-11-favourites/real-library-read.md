# Favourites: dated top-20 real-library read

**Status: template only. Not run.** The read is the operator's (spec §7.10): it needs the
live database, migration 0025 applied there, Dennie's choice of five favourites, and the
analysis-loop container recipe from `CLAUDE.md`. Nothing in this branch ran it, and nothing
below is a result.

Branch read: `claude/favourites-opener` at `<commit>`. Policy `evidence-v1.8.0-declared-favourites`.
Date of the read: `<YYYY-MM-DD>`. Read by: `<name>`.

## What the preview does

`backend/scripts/preview_runs.py` builds the account's profile snapshot inside one session,
generates a run per mode and scope with the canonical generator, prints names, app ids and
cited reasons, and rolls everything back. No run is saved, no quota is charged, no snapshot
persists. `--favourite PROMPT:APP_ID` (repeatable) puts favourites in memory before retrieval
and ranking; given at least once, it replaces the saved set for that read, so a read repeats
exactly. Without it the owner's saved favourites load, and the database must already carry
migration 0025 (the script reads that table either way). Use a `top_five:` prompt key for all
five so the five match what the page would send. A native PlayStation row has a negative app id.

## Commands

Run each twice per mode and scope pair: once without `--favourite` (the baseline, taken while
no favourite is saved for the account) and once with the five Dennie chooses. Replace the
steam id and app ids; keep `--top 20`.

```bash
python scripts/preview_runs.py --steam-id <id> --top 20 > read-without.txt
python scripts/preview_runs.py --steam-id <id> --top 20 \
  --favourite top_five:<app_id_1> --favourite top_five:<app_id_2> \
  --favourite top_five:<app_id_3> --favourite top_five:<app_id_4> \
  --favourite top_five:<app_id_5> > read-with.txt
```

Both default to modes similar, playstyle, mood and scopes library, discovery. Run them in the
throwaway container from the private api image with this branch's `src` mounted read-only,
exactly as the analysis loop does. Keep the two output files out of Git: they name the
owner's library. Copy only the figures below, with game names, into this file.

## The five checks

1. **No declared favourite appears as a pick.** In every mode and scope of the with-run, none of
   the five is in the top 20.
2. **No edition of a favourite is cited by that favourite.** No pick's reason cites a favourite
   that is an edition or version of the pick itself.
3. **Picks no favourite touched keep their reason and order.** Take the picks of the with-run that
   do not cite a favourite; their reasons are the same as in the baseline and their relative
   order is unchanged.
4. **How many of the top 20 cite a favourite, per mode.**
5. **In Similar, whether favourites crowd out observed anchors.** Count the observed anchors that
   still lead a pick (anchors line of the output) with and without.

If check 5 shows crowding, the fallback is to drop the Similar-scoring input (one change in
`recommender/pipeline.py`) and keep retrieval plus reasons. That is a judgement made from this
read, not a rule set in advance.

## Favourites used

| Slot | App id | Name | Chosen by |
|------|--------|------|-----------|
| 1 | | | |
| 2 | | | |
| 3 | | | |
| 4 | | | |
| 5 | | | |

## Results

### Checks 1 to 3 (pass or fail, with the case if it failed)

| Mode / scope | 1 No favourite as pick | 2 No edition self-citation | 3 Untouched picks unchanged |
|--------------|------------------------|----------------------------|-----------------------------|
| similar / library | | | |
| similar / discovery | | | |
| playstyle / library | | | |
| playstyle / discovery | | | |
| mood / library | | | |
| mood / discovery | | | |

### Check 4: picks in the top 20 that cite a favourite

| Mode / scope | Without | With | Cited favourites (names) |
|--------------|---------|------|--------------------------|
| similar / library | | | |
| similar / discovery | | | |
| playstyle / library | | | |
| playstyle / discovery | | | |
| mood / library | | | |
| mood / discovery | | | |

### Check 5: Similar, observed anchors against favourites

| Scope | Anchors leading a pick, without | Anchors leading a pick, with | Picks led by a favourite | Judgement |
|-------|---------------------------------|------------------------------|--------------------------|-----------|
| library | | | | |
| discovery | | | | |

## Factual top-20 inspection

For each mode and scope, list the top 20 of the with-run and read each reason against the
catalog. A reason is a fact if every cited title is in the owner's declared set or history and
the shared property is one the two catalog rows both carry. This read is not calibration and
says nothing about usefulness.

| Mode / scope | Reasons checked | Reasons that did not hold (rank, pick, why) |
|--------------|-----------------|---------------------------------------------|
| similar / library | | |
| similar / discovery | | |
| playstyle / library | | |
| playstyle / discovery | | |
| mood / library | | |
| mood / discovery | | |

## Decision

`<keep as built | drop the Similar-scoring input | other, with reason>`
