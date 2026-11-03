"""Rollback-only real-library read: anchors, retrieval coverage, picks and cited reasons.

Builds the account's profile snapshot inside one session (add + flush, never committed),
loads the real ranking inputs from it, generates a run per requested mode and scope with
the canonical generator, prints what the cards would say, and rolls everything back. No
run is saved, no quota is charged, no snapshot persists. Names and app ids only.

Usage (from backend, with DATABASE_URL pointing at the account's database; inside the
private api container this is the mounted .env):
    python scripts/preview_runs.py --steam-id <id> [--modes similar,playstyle,mood]
        [--scopes library,discovery] [--top 12]

To read a checkout's code against the live database without deploying it, run it in a
throwaway container from the private api image with that checkout's `src` mounted
read-only (see CLAUDE.md, "Analysis loop").
"""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select

from hyperion.auth.models import User
from hyperion.db import dispose_engine, get_sessionmaker
from hyperion.models.catalog_game import CatalogGame
from hyperion.profile import service as profiles
from hyperion.profile.builder import BUILDER_VERSION
from hyperion.recommendation_runs.inputs import load_inputs
from hyperion.recommender import channels
from hyperion.recommender.contracts import Mode, PilotFlags, RunContext, RunRequest, Scope
from hyperion.recommender.pipeline import rank_candidates
from hyperion.recommender.run_adapter import build_generated_run
from hyperion.recommender.version import EVIDENCE_POLICY_VERSION

MODES: tuple[Mode, ...] = ("similar", "playstyle", "mood")
SCOPES: tuple[Scope, ...] = ("library", "discovery", "either")


def _num(value: object) -> float:
    return float(value) if isinstance(value, (int, float)) else 0.0


def _reason(item: object, names: Mapping[int, str]) -> str:
    explanation = getattr(item, "explanation", {})
    for fact in explanation.get("facts", ()):
        if not isinstance(fact, Mapping):
            continue
        if fact.get("kind") not in ("played_tag_overlap", "explicit_interest"):
            continue
        detail = fact.get("detail", {})
        label = detail.get("facet_label") or detail.get("facet") or "-"
        if detail.get("facet_id"):
            label = f"{label} (subgenre)"  # the card prints the subgenre's display name
        cited = tuple(a for a in fact.get("app_ids", ()) if isinstance(a, int))
        examples = ", ".join(names.get(a, str(a)) for a in cited[:2])
        extra = f" +{len(cited) - 2}" if len(cited) > 2 else ""
        return f"{label}: {examples}{extra}"
    return str(explanation.get("reason_codes", ("-",))[0])


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steam-id", type=int, required=True)
    parser.add_argument("--modes", default="similar,playstyle,mood")
    parser.add_argument("--scopes", default="library,discovery")
    parser.add_argument("--top", type=int, default=12)
    args = parser.parse_args()
    if not 1 <= args.steam_id < 2**63:
        parser.error("--steam-id must be a positive signed 64-bit integer")
    modes = [m for m in args.modes.split(",") if m]
    scopes = [s for s in args.scopes.split(",") if s]
    if not modes or any(m not in MODES for m in modes):
        parser.error(f"--modes must be a comma-separated subset of {', '.join(MODES)}")
    if not scopes or any(s not in SCOPES for s in scopes):
        parser.error(f"--scopes must be a comma-separated subset of {', '.join(SCOPES)}")
    print(f"policy={EVIDENCE_POLICY_VERSION} builder={BUILDER_VERSION}")
    factory = get_sessionmaker()
    try:
        async with factory() as session:
            user = await session.scalar(select(User).where(User.steam_id == args.steam_id))
            if user is None:
                raise SystemExit("no such user")
            generation = user.auth_generation
            await session.rollback()
        now = datetime.now(UTC)
        for mode in modes:
            for scope in scopes:
                request = RunRequest(uuid4(), mode, RunContext(), now, scope=scope)
                async with factory() as session:
                    try:
                        snapshot = await profiles.get_profile_snapshot(
                            session, args.steam_id, now, expected_auth_generation=generation
                        )
                        captured = await load_inputs(
                            session, args.steam_id, request, expected_auth_generation=generation
                        )
                        inputs = replace(captured.ranking, previous_suggested_app_ids=frozenset())
                        # One retrieval feeds both the printed anchors and the run, exactly
                        # as the canonical generator composes them.
                        detailed = await channels.retrieve_candidates_detailed(
                            session, inputs, request
                        )
                        traces = rank_candidates(
                            detailed.candidates,
                            inputs,
                            request,
                            PilotFlags(),
                            affinity=detailed.affinity,
                        )
                        run = build_generated_run(
                            traces,
                            inputs,
                            request,
                            notes=detailed.notes,
                            sampling_seed=detailed.sampling_seed,
                            candidates=detailed.candidates,
                            tag_idf=detailed.tag_idf,
                        )
                        needed = {i.app_id for i in run.items[: args.top]}
                        for item in run.items[: args.top]:
                            facts = item.explanation.get("facts", ())
                            for fact in facts if isinstance(facts, tuple) else ():
                                if isinstance(fact, Mapping):
                                    needed.update(
                                        a for a in fact.get("app_ids", ()) if isinstance(a, int)
                                    )
                        rows = await session.execute(
                            select(CatalogGame.app_id, CatalogGame.name).where(
                                CatalogGame.app_id.in_(needed)
                            )
                        )
                        names = {app: name for app, name in rows}
                    finally:
                        await session.rollback()
                anchors = [
                    f"{a.source}:{a.facets[0] if a.facets else (a.tags[0] if a.tags else '-')}"
                    f"({len(a.app_ids) + len(a.external_ids)})"
                    for a in detailed.affinity.anchors
                ]
                print(f"\n=== {mode} / {scope}  snapshot={snapshot.builder_version}")
                print(f"anchors: {anchors}")
                coverage = ", ".join(
                    f"{c}={v.returned}/{v.requested}{' EXHAUSTED' if v.exhausted else ''}"
                    for c, v in detailed.coverage.items()
                    if v.requested
                )
                print(f"coverage: {coverage}")
                print(f"notes={list(detailed.notes)} candidates={len(detailed.candidates)}")
                by_app = {t.app_id: t for t in run.candidate_snapshot}
                for item in run.items[: args.top]:
                    f = by_app[item.app_id].features
                    print(
                        f"{item.rank:>3} {names.get(item.app_id, item.app_id)!s:<42.42} "
                        f"{item.pool:<7} cos={_num(f.get('anchor_cosine')):.3f} "
                        f"ovl={_num(f.get('overlap')):.3f} rel={_num(f.get('relevance')):.3f} "
                        f"[{item.explanation.get('strength')}] {_reason(item, names)}"
                    )
    finally:
        await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
