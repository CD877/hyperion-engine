from hyperion.evaluation.runner import freeze_capture, run_comparison


async def test_recorded_only_comparison_reuses_original_outputs(capture):
    freeze_capture(capture, capture.parent / "frozen-v1")
    report = await run_comparison(
        capture.parent / "frozen-v1", capture.parent / "recorded", ("legacy", "familiar-only")
    )
    assert report["arms"] == []
    assert report["recorded_comparators"]
    assert all(row["basis"] == "recorded_original_output" for row in report["recorded_comparators"])
