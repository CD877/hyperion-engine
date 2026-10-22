# Catalog growth toward the long tail

Measured **2026-10-22** against live public endpoints. Cost: free (no key, no paid API),
about 6 hours of paced background requests for roughly doubling the catalog.

## What exists to grow into

| Source | Gives | Limit seen | Verdict |
| --- | --- | --- | --- |
| SteamSpy `request=all` | 87 pages, 86,544 rows, **82,518 distinct apps**: name, positive/negative reviews, owner bucket, playtime, price. No tags. | 0.2 s and ~350 KB per page; no throttling at 5 s spacing (SteamSpy documents 1/minute for this call) | The list and the quality floor |
| SteamSpy `request=appdetails` | The same stats **plus tags**, one app per call | 0.1 s per call, asked to stay at 1/s | The tag source (only free per-app tag source) |
| Steam store search (`category1=998`) | 164,757 games out of 272,625 searchable apps | one 429 in ~90 calls at 1.5 s | Count only; HTML, no tags |
| Steam store `appdetails` | `type`, genres; no user tags, no review counts | ~200 per 5 minutes | Not needed |
| `ISteamApp/GetAppList` | removed (404) | n/a | Unusable |
| `IStoreService/GetAppList` | ids and names only | needs the owner's free key (403 without) | Phase 2 only |

The paged SteamSpy list shifts between requests: 86,544 rows hold 82,518 distinct ids
(4.7% duplicates), so one crawl can miss a few apps. Re-runs converge.

The current 19,274 rows are the top of that list by reviews: the 20,000th app in the
fresh crawl has 152 reviews, so the catalog floor today is about 165 reviews.

## Quality floor and what it buys

New rows over today's catalog, per floor (positive ratio >= 0.6, obvious non-games such
as soundtracks, demos, playtests and dedicated servers dropped by name):

| Floor | New rows | Catalog after | Tag requests at 1.1 s |
| --- | --- | --- | --- |
| >= 50 reviews | 9,833 | ~29k | 3.0 h |
| >= 30 reviews | 15,477 | ~35k | 4.7 h |
| **>= 20 reviews (default)** | **20,697** | **~40k** | **6.3 h** |
| >= 10 reviews | 30,047 | ~49k | 9.2 h |

Default floor: 20 reviews, 60% positive, and at least 3 distinct SteamSpy tags (a
45-app tail sample had 0 tagless, 3 with <= 2 tags, 7 with <= 4). The engine already
flags rows under 50 reviews as limited evidence (`recommender/channels.py`).

**x4 (80k) is not reachable from SteamSpy's list without junk**: the whole list is 82.5k
and nearly half of it has under 20 reviews. Reaching it needs Steam games SteamSpy does not
list. A 63-game sample of those had 14% with >= 50 reviews (wide interval). That is
Phase 2 below, not recommended until the owner sees whether Phase 1 already fixes
"samey" picks.

## How it runs

`python -m hyperion.catalog grow` (new, `catalog/growth.py`):

1. Crawl the SteamSpy listing (87 pages, ~3 min, ~30 MB).
2. Keep apps that clear the floor and are neither stored nor skip-listed; best reviewed first.
3. For up to `--limit` of them, fetch real tags at `--delay` (1.1 s). Insert a row only
   when the tags clear `--min-tags`, so retrieval never sees a half-built row. Name,
   reviews, owners and playtime come from SteamSpy as-is. No vector, HLTB hours, platform
   or IGDB id is invented; those come from `embed` / `enrich` / later steps.
4. Commit every 250 rows (each commit bumps the catalog version once).

Safety: stored apps are never refetched or modified; apps with no usable tags go into a
Redis skip set (30-day expiry) so they cost one request ever; 20 consecutive transport
failures abort the run; a Ctrl-C or crash keeps every committed batch and a re-run
continues. `--dry-run` reports counts and writes nothing. Do not run it together with
`tag-details`.

`python -m hyperion.catalog refresh-index` runs `ANALYZE catalog_games` and recomputes
the tag IDF for the current catalog version. The API keys its IDF cache on that version,
which every insert bumps, so no API restart is needed. It prints aggregate counts only.

**Other steps and costs**

| Step | Cost |
| --- | --- |
| `embed` | MiniLM measured at ~700 texts/s on this PC's 16-thread CPU, so 21k rows is about 30 s and 60k about 90 s; plan a few minutes in the container. One transaction locks every catalog row, so stop the worker meanwhile. Use `--batch-size 256` (one version bump per batch). |
| `enrich` (HLTB) | Skip for the tail: 0.5 s per query, low hit rate, null HLTB is already handled by the played-out filter. |
| Disk | About 3.5 KB per row (vector 1.5 KB, tags, identity rows, GIN index): roughly +75 MB for 21k rows (estimate; check `refresh-index` and the next backup size). No ANN index exists, so there is nothing to rebuild. |
| Calls | ~87 listing pages plus up to ~20.7k SteamSpy `appdetails`. Zero Steam API calls. |

## Effects to expect

- Every committed batch bumps the catalog version, which invalidates saved recommendation
  runs and triggers one IDF recompute per API process. Prefer idle hours for chunks.
- The explore channel samples uniformly across the catalog, so about half of its pool
  becomes floor-passing tail games. That is the intent. Run `embed` after each chunk:
  until then new rows have no vector and show up only through explore and tag matching.
- Larger catalog shifts IDF values, which can move the profile fingerprint. After the
  last chunk, read the owner's Discovery top 20 against what it was before (the standing
  rule: tests prove the math, not the product).

## Operator commands (build session, with the owner's go-ahead)

Needs an image containing this branch. No migration. Container names are from the 3d17580
handover; confirm with `docker ps`.

```bash
# 0. Backup first (rollback = restore this), then record the owner's current top 20.
just backup --project hyperion-private-e09811888780 --container hyperion-private-e09811888780-postgres --database EXACT_DB --user EXACT_ROLE --file hyperion-pre-catalog-growth.sql.gz

# 1. Sizing, writes nothing. Expect scanned ~82k, eligible ~37k, candidates ~20.7k.
docker exec hyperion-private-e09811888780-api-1 python -m hyperion.catalog grow --dry-run

# 2. One chunk (~1.5 h). Repeat until the output shows attempted < 5000 or candidates ~0.
docker exec hyperion-private-e09811888780-api-1 python -m hyperion.catalog grow --limit 5000

# 3. After each chunk (or once at the end): vectors for the new rows.
docker stop hyperion-private-e09811888780-worker-1
docker exec hyperion-private-e09811888780-api-1 python -m hyperion.catalog embed --batch-size 256
docker start hyperion-private-e09811888780-worker-1

# 4. At the end.
docker exec hyperion-private-e09811888780-api-1 python -m hyperion.catalog refresh-index
docker exec hyperion-private-e09811888780-api-1 python -m hyperion.catalog assign-identities --check
```

Pass `--min-reviews 10` to `grow` for the larger tier (~49k rows, 9 h). Stopping a run is
safe at any time.

## Phase 2 (not built)

Steam games SteamSpy does not list: ids from `IStoreService/GetAppList` with the owner's
existing key (about 4 calls of 50k), then a per-app `appreviews` review count as the
floor before spending a tag request. Unmeasured: `appreviews` rate limit for ~100k ids.
Revisit only if Phase 1 leaves the owner wanting more variety.
