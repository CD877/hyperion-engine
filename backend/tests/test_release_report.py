"""Pure release evidence tests: no application import, SQL, provider or private data."""

import copy
import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "release-report.py"
REVISION = "a" * 40


def evaluator():
    assert SCRIPT.is_file(), "release evidence evaluator has not been implemented"
    return runpy.run_path(str(SCRIPT))["evaluate_release"]


def proof(status="passed"):
    return {
        "status": status,
        "source_revision": REVISION,
        "applies_to_revision": REVISION,
        "evidence": ["docs/evidence/synthetic-test-only.md"],
    }


def complete_private_report_fixture():
    suites = {}
    for name in ("backend", "frontend", "browser"):
        suites[name] = {**proof(), "passed": 10, "failed": 0, "errors": 0, "skipped": 0}
    steam = {
        **proof(),
        "origin": "http://127.0.0.1:3000",
        "performed_at_utc": "2026-10-16T01:00:00Z",
        "provider": "steam",
        "steps": {
            name: True
            for name in (
                "connect",
                "genuine_login",
                "callback_session_cookie",
                "sync",
                "profile_evidence",
                "correction",
                "canonical_decision",
                "intent",
                "logout_invalidation",
            )
        },
    }
    return {
        "schema_version": 1,
        "revision": REVISION,
        "dirty": False,
        "generated_at_utc": "2026-10-16T02:00:00Z",
        "environment": {
            "name": "synthetic-validator-fixture",
            "runtime_revision": REVISION,
            "origin": "http://127.0.0.1:3000",
            "runtime_evidence": proof(),
        },
        "test_totals": suites,
        "known_failures": [],
        "browser_mock_provider": True,
        "steam_operator_proof": steam,
        "versions": {
            key: "synthetic-v1" for key in ("profile", "catalog", "scorer", "config", "schema")
        },
        "evaluation_artifact": {
            key: proof()
            for key in (
                "fixed_corpus",
                "prohibited_regressions",
                "coverage_diversity",
                "storage_budget",
                "latency_budget",
                "qualitative_top20",
            )
        },
        "data_as_of": {
            "observed_at_utc": "2026-10-16T01:00:00Z",
            "valid_until_utc": "2026-10-17T01:00:00Z",
            "freshness": "current",
            "disclosure": "Synthetic test fixture only; not release evidence.",
            "evidence": ["docs/evidence/synthetic-test-only.md"],
        },
        "backup_restore": proof(),
        "private_network_checks": {
            key: proof()
            for key in (
                "binding",
                "datastore_isolation",
                "redis_auth",
                "readyz",
                "origin_cookie",
                "secret_rotation",
            )
        },
        "security_claims": {
            key: proof()
            for key in (
                "auth_account_context_csrf",
                "export_erasure",
                "secret_scan",
                "dependency_scan",
                "package_smoke",
            )
        },
        "product_outcomes": [],
        "studies": {
            "personal_efficacy": proof("not_assessed"),
            "friend_transfer": proof("not_assessed"),
        },
        "public_checks": {
            key: proof("not_assessed")
            for key in (
                "public_ingress_proxy",
                "rate_load_isolation",
                "export_erasure",
                "xss_csp_hsts",
                "observation_period",
                "dependency_scans",
                "secret_scan_30_commits",
                "dependabot_triage",
                "backup_offhost_restore",
                "ssh_hardening",
                "deferred_items_review",
                "design_risk_update",
                "second_pair_security_review",
                "legacy_context_retired",
            )
        },
        "limitations": ["Synthetic fixture; never write this as an actual report."],
    }


def action(app_id=1, **changes):
    result = {
        "kind": "started",
        "app_id": app_id,
        "title_group": f"title-{app_id}",
        "run_id": "synthetic-run",
        "impression_id": "synthetic-impression",
        "date": "2026-10-16",
        "user_reported": True,
        "useful": True,
        "new_to_user": True,
        "shown_at_utc": "2026-10-16T00:00:00Z",
        "awareness_at_utc": "2026-10-16T00:01:00Z",
        "action_at_utc": "2026-10-16T00:02:00Z",
        "visible_exposure": True,
        "evidence": ["docs/evidence/synthetic-test-only.md"],
    }
    result.update(changes)
    return result


def test_complete_private_evidence_does_not_require_human_efficacy():
    result = evaluator()(complete_private_report_fixture())
    assert result["private_release_ready"] is True
    assert result["gates"]["M2_private_technical"]["status"] == "passed"
    assert result["gates"]["M3_personal_efficacy"]["status"] == "not_assessed"
    assert result["gates"]["M4_friend_transfer"]["status"] == "not_assessed"
    assert result["public_release_ready"] is False


@pytest.mark.parametrize(
    "field", ["steam_operator_proof", "backup_restore", "versions", "test_totals"]
)
def test_missing_mandatory_evidence_never_passes(field):
    report = complete_private_report_fixture()
    del report[field]
    result = evaluator()(report)
    assert result["private_release_ready"] is False
    assert result["validation_errors"]


@pytest.mark.parametrize(
    "change", ["missing_step", "mock", "old_revision", "other_origin", "future"]
)
def test_live_steam_cannot_be_replaced_by_partial_mock_or_borrowed_proof(change):
    report = complete_private_report_fixture()
    steam = report["steam_operator_proof"]
    if change == "missing_step":
        steam["steps"]["logout_invalidation"] = False
    elif change == "mock":
        steam["provider"] = "mock"
    elif change == "old_revision":
        steam["applies_to_revision"] = "b" * 40
    elif change == "other_origin":
        steam["origin"] = "http://127.0.0.1:9999"
    else:
        steam["performed_at_utc"] = "2026-10-18T01:00:00Z"
    assert evaluator()(report)["private_release_ready"] is False


@pytest.mark.parametrize("counter", ["failed", "errors", "skipped"])
def test_suite_failure_error_or_skip_blocks_private(counter):
    report = complete_private_report_fixture()
    report["test_totals"]["backend"][counter] = 1
    assert evaluator()(report)["private_release_ready"] is False


@pytest.mark.parametrize("change", ["expired", "stale", "unknown", "undisclosed", "future"])
def test_stale_expired_unknown_or_undisclosed_data_blocks_private(change):
    report = complete_private_report_fixture()
    data = report["data_as_of"]
    if change == "expired":
        data["valid_until_utc"] = "2026-10-15T01:00:00Z"
    elif change in ("stale", "unknown"):
        data["freshness"] = change
    elif change == "undisclosed":
        data["disclosure"] = ""
    else:
        data["observed_at_utc"] = "2026-10-18T01:00:00Z"
    assert evaluator()(report)["private_release_ready"] is False


@pytest.mark.parametrize(
    "field", ["backup_restore", "evaluation_artifact", "private_network_checks", "security_claims"]
)
def test_missing_or_failed_required_proofs_block_private(field):
    report = complete_private_report_fixture()
    target = report[field]
    if "status" not in target:
        target = target[next(iter(target))]
    target["status"] = "failed"
    assert evaluator()(report)["gates"]["M2_private_technical"]["status"] == "failed"
    target["status"] = "not_assessed"
    assert evaluator()(report)["private_release_ready"] is False


def test_dirty_runtime_mismatch_and_known_blocking_failure_block_private():
    for update in (
        {"dirty": True},
        {"known_failures": [{"blocking": True, "reference": "docs/evidence/synthetic-failure.md"}]},
    ):
        report = complete_private_report_fixture()
        report.update(update)
        assert evaluator()(report)["private_release_ready"] is False
    report = complete_private_report_fixture()
    report["environment"]["runtime_revision"] = "b" * 40
    assert evaluator()(report)["private_release_ready"] is False


def test_intention_does_not_satisfy_acted_on_gate():
    report = complete_private_report_fixture()
    report["product_outcomes"] = [{"kind": "intended_play", "run_id": "fixture-run"}]
    result = evaluator()(report)
    assert result["acted_on_count"] == 0
    assert result["public_release_ready"] is False


@pytest.mark.parametrize(
    "change", ["legacy", "not_reported", "no_reference", "no_date", "future_date"]
)
def test_ambiguous_outcomes_do_not_count(change):
    report = complete_private_report_fixture()
    outcome = action()
    if change == "legacy":
        outcome["kind"] = "legacy_ambiguous"
    elif change == "not_reported":
        outcome["user_reported"] = False
    elif change == "no_reference":
        del outcome["impression_id"]
    elif change == "no_date":
        del outcome["date"]
    else:
        outcome["date"] = "2026-10-17"
    report["product_outcomes"] = [outcome]
    assert evaluator()(report)["acted_on_count"] == 0


def test_distinct_actual_actions_keep_novelty_separate_from_utility():
    report = complete_private_report_fixture()
    report["product_outcomes"] = [
        action(1),
        action(1, kind="bought"),
        action(2, new_to_user=False),
        action(3, useful=False),
    ]
    result = evaluator()(report)
    assert result["acted_on_count"] == 3
    assert result["unexpected_acted_on_count"] == 1
    assert result["gates"]["M3_personal_efficacy"]["status"] == "not_assessed"


def test_unannotated_editions_cannot_claim_semantic_discovery_gate():
    report = complete_private_report_fixture()
    report["product_outcomes"] = [action(i, title_group=None) for i in range(1, 4)]
    result = evaluator()(report)
    assert result["acted_on_count"] == 3
    assert result["unexpected_acted_on_count"] is None
    assert result["title_group_coverage"] == {"annotated": 0, "eligible": 3}
    assert result["public_release_ready"] is False


def test_public_requires_all_later_security_and_human_study_evidence():
    report = complete_private_report_fixture()
    report["product_outcomes"] = [action(i) for i in range(1, 4)]
    for item in report["studies"].values():
        item["status"] = "passed"
    for item in report["public_checks"].values():
        item["status"] = "passed"
    assert evaluator()(report)["public_release_ready"] is True
    report["public_checks"]["second_pair_security_review"]["status"] = "not_assessed"
    assert evaluator()(report)["public_release_ready"] is False


@pytest.mark.parametrize(
    "mutation", ["extra", "private_id", "cookie", "bad_time", "bool_count", "bad_ref"]
)
def test_shareable_schema_rejects_extra_private_or_malformed_fields(mutation):
    report = complete_private_report_fixture()
    if mutation == "extra":
        report["feedback_text"] = "must never be accepted"
    elif mutation == "private_id":
        report["limitations"] = ["Account 76561190000000000"]
    elif mutation == "cookie":
        report["environment"]["cookie"] = "secret"
    elif mutation == "bad_time":
        report["generated_at_utc"] = "2026-10-16T02:00:00"
    elif mutation == "bool_count":
        report["test_totals"]["backend"]["passed"] = True
    else:
        report["backup_restore"]["evidence"] = ["https://example.com/?token=private"]
    result = evaluator()(report)
    assert result["validation_errors"]
    assert result["private_release_ready"] is False


def test_evaluation_is_deterministic_and_does_not_mutate_input():
    report = complete_private_report_fixture()
    before = copy.deepcopy(report)
    assert evaluator()(report) == evaluator()(report)
    assert report == before


def test_cli_writes_validated_report_and_refuses_overwrite(tmp_path):
    input_path = tmp_path / "sanitized.json"
    output_path = tmp_path / "report.json"
    input_path.write_text(json.dumps(complete_private_report_fixture()), encoding="utf-8")
    command = [
        sys.executable,
        str(SCRIPT),
        "--input",
        str(input_path),
        "--output",
        str(output_path),
    ]
    run = subprocess.run(command, capture_output=True, text=True, check=False)
    assert run.returncode == 0, run.stderr
    emitted = json.loads(output_path.read_text(encoding="utf-8"))
    assert emitted["private_release_ready"] is True
    assert emitted["public_release_ready"] is False
    assert evaluator()(emitted)["validation_errors"] == []
    assert subprocess.run(command, capture_output=True, check=False).returncode == 2


def test_cli_rejects_invalid_input_without_creating_report_or_echoing_values(tmp_path):
    input_path = tmp_path / "invalid.json"
    output_path = tmp_path / "report.json"
    report = complete_private_report_fixture()
    report["feedback_text"] = "do-not-echo-this-private-value"
    input_path.write_text(json.dumps(report), encoding="utf-8")
    run = subprocess.run(
        [sys.executable, str(SCRIPT), "--input", str(input_path), "--output", str(output_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 2
    assert not output_path.exists()
    assert "do-not-echo-this-private-value" not in run.stderr + run.stdout


@pytest.mark.parametrize(
    "change", ["no_refs", "no_source", "wrong_target", "unknown_version", "empty_suite"]
)
def test_status_word_alone_never_certifies_evidence(change):
    report = complete_private_report_fixture()
    if change == "no_refs":
        report["backup_restore"]["evidence"] = []
    elif change == "no_source":
        report["backup_restore"]["source_revision"] = None
    elif change == "wrong_target":
        report["backup_restore"]["applies_to_revision"] = "b" * 40
    elif change == "unknown_version":
        report["versions"]["scorer"] = None
    else:
        report["test_totals"]["backend"]["passed"] = 0
    assert evaluator()(report)["private_release_ready"] is False


def test_pre_action_known_status_cannot_become_unexpected_win():
    report = complete_private_report_fixture()
    report["product_outcomes"] = [action(1, kind="intended_play", new_to_user=False), action(1)]
    result = evaluator()(report)
    assert result["acted_on_count"] == 1
    assert result["unexpected_acted_on_count"] == 0


def test_edition_annotation_conflict_is_unknown_and_editions_deduplicate():
    report = complete_private_report_fixture()
    report["product_outcomes"] = [
        action(1, title_group="same-game"),
        action(2, title_group="same-game"),
    ]
    assert evaluator()(report)["unexpected_acted_on_count"] == 1
    report["product_outcomes"].append(action(1, title_group="contradictory-game"))
    assert evaluator()(report)["unexpected_acted_on_count"] is None


@pytest.mark.parametrize("change", ["keyword", "type", "format", "reference"])
def test_owned_schema_changes_fail_closed_when_not_supported(change):
    module = runpy.run_path(str(SCRIPT))
    node = {"type": "string"}
    if change == "keyword":
        node["oneOf"] = []
    elif change == "type":
        node["type"] = "number"
    elif change == "format":
        node["format"] = "email"
    else:
        node["$ref"] = "https://example.com/remote-schema"
    with pytest.raises(ValueError, match="unsupported"):
        module["_check_schema"](node)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1, True])
def test_invalid_counters_fail_closed(value):
    report = complete_private_report_fixture()
    report["test_totals"]["backend"]["passed"] = value
    result = evaluator()(report)
    assert result["validation_errors"]
    assert result["private_release_ready"] is False


@pytest.mark.parametrize("same_group", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
def test_earlier_known_testimony_without_action_blocks_later_novelty(same_group, reverse):
    report = complete_private_report_fixture()
    earlier = action(1, kind="intended_play", new_to_user=False, action_at_utc=None)
    later = action(
        2 if same_group else 1,
        title_group="title-1",
        shown_at_utc="2026-10-16T00:30:00Z",
        awareness_at_utc="2026-10-16T00:31:00Z",
        action_at_utc="2026-10-16T00:32:00Z",
    )
    earlier.pop("date")
    report["product_outcomes"] = [later, earlier] if reverse else [earlier, later]
    result = evaluator()(report)
    assert result["validation_errors"] == []
    assert result["acted_on_count"] == 1
    assert result["unexpected_acted_on_count"] == 0


@pytest.mark.parametrize("reverse", [False, True])
def test_future_known_testimony_cannot_erase_earlier_unexpected_action(reverse):
    report = complete_private_report_fixture()
    earlier = action()
    later = action(
        kind="intended_play",
        new_to_user=False,
        action_at_utc=None,
        shown_at_utc="2026-10-16T00:30:00Z",
        awareness_at_utc="2026-10-16T00:31:00Z",
    )
    report["product_outcomes"] = [later, earlier] if reverse else [earlier, later]
    result = evaluator()(report)
    assert result["validation_errors"] == []
    assert result["unexpected_acted_on_count"] == 1


def test_introduction_followup_preserves_original_awareness_without_recounting_later_exposure():
    report = complete_private_report_fixture()
    introduction = action(kind="intended_play", action_at_utc=None)
    followup = action()
    later = action(
        2,
        title_group="title-1",
        shown_at_utc="2026-10-16T00:30:00Z",
        awareness_at_utc="2026-10-16T00:31:00Z",
        action_at_utc="2026-10-16T00:32:00Z",
    )
    report["product_outcomes"] = [later, followup, introduction]
    result = evaluator()(report)
    assert result["acted_on_count"] == 2
    assert result["unexpected_acted_on_count"] == 1
    report["product_outcomes"] = [introduction, later]
    assert evaluator()(report)["unexpected_acted_on_count"] == 0


@pytest.mark.parametrize(
    "change",
    ["missing", "after_action", "before_shown", "future_action", "wrong_date", "invisible"],
)
def test_unknown_or_invalid_prospective_chronology_preserves_basic_count_but_not_discovery(change):
    report = complete_private_report_fixture()
    outcome = action()
    if change == "missing":
        for name in ("shown_at_utc", "awareness_at_utc", "action_at_utc"):
            outcome.pop(name)
    elif change == "after_action":
        outcome["awareness_at_utc"] = "2026-10-16T00:03:00Z"
    elif change == "before_shown":
        outcome["awareness_at_utc"] = "2026-10-15T23:59:00Z"
    elif change == "future_action":
        outcome["action_at_utc"] = "2026-10-16T03:00:00Z"
    elif change == "wrong_date":
        outcome["date"] = "2026-10-15"
    else:
        outcome["visible_exposure"] = False
    report["product_outcomes"] = [outcome]
    result = evaluator()(report)
    assert result["validation_errors"] == []
    assert result["acted_on_count"] == 1
    assert result["unexpected_acted_on_count"] is None
    assert result["public_release_ready"] is False


@pytest.mark.parametrize("timestamp", ["2026-10-16Z", "20261016T020000Z", "2026-10-16 02:00:00Z"])
def test_non_rfc3339_timestamps_are_invalid_evidence_not_readiness_or_exceptions(timestamp):
    report = complete_private_report_fixture()
    report["generated_at_utc"] = timestamp
    result = evaluator()(report)
    assert result["validation_errors"]
    assert result["private_release_ready"] is False


@pytest.mark.parametrize(
    "value,valid",
    [(10**400, True), (-(10**400), False)],
    ids=["positive_10_pow_400", "negative_10_pow_400"],
)
def test_arbitrary_precision_json_integer_has_controlled_evaluation(value, valid):
    report = complete_private_report_fixture()
    report["test_totals"]["backend"]["passed"] = value
    result = evaluator()(report)
    assert bool(result["validation_errors"]) is not valid
    assert result["private_release_ready"] is valid


@pytest.mark.parametrize(
    "value,expected_exit",
    [(10**400, 0), (-(10**400), 2)],
    ids=["positive_10_pow_400", "negative_10_pow_400"],
)
def test_cli_handles_large_json_integer_without_traceback_or_partial_report(
    tmp_path, value, expected_exit
):
    report = complete_private_report_fixture()
    report["test_totals"]["backend"]["passed"] = value
    input_path = tmp_path / "large-integer-evidence.json"
    output_path = tmp_path / "large-integer-report.json"
    input_path.write_text(json.dumps(report), encoding="utf-8")
    command = [
        sys.executable,
        str(SCRIPT),
        "--input",
        str(input_path),
        "--output",
        str(output_path),
    ]
    run = subprocess.run(command, capture_output=True, text=True, check=False)
    assert run.returncode == expected_exit, run.stderr
    assert "Traceback" not in run.stderr
    if expected_exit == 0:
        emitted = json.loads(output_path.read_text(encoding="utf-8"))
        assert emitted["test_totals"]["backend"]["passed"] == value
        assert emitted["private_release_ready"] is True
    else:
        assert not output_path.exists()
        assert "report.test_totals.backend.passed: invalid number" in run.stderr
        assert str(value) not in run.stderr
