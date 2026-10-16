import json

import pytest

from hyperion.evaluation.adapters import build_frozen_inputs
from hyperion.evaluation.dataset import validate_capture


def test_frozen_title_groups_preserve_explicit_editions_and_reject_ambiguous_members(capture):
    manifest = json.loads(capture.read_text())
    manifest["title_groups"] = [{"group_id": "synthetic-editions", "app_ids": [2, 99]}]
    capture.write_text(json.dumps(manifest))
    value = build_frozen_inputs(validate_capture(capture))
    assert dict(value.title_groups) == {2: "synthetic-editions", 99: "synthetic-editions"}
    manifest["title_groups"].append({"group_id": "other", "app_ids": [99]})
    capture.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="title group"):
        build_frozen_inputs(validate_capture(capture))
