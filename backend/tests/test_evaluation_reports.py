"""Score limits and the origin information in reports."""
import re

import pytest

from evaluation.dataset import DatasetError
from evaluation.reports import below_limits, dataset_fingerprint, origin

RESULTS = {"app": {"metrics": {"precision@3": 0.8, "recall@3": 0.5}}}


def test_scores_at_or_above_the_limit_pass():
    assert below_limits(RESULTS, {"app": {"precision@3": 0.8, "recall@3": 0.4}}) == []


def test_a_lower_score_is_reported():
    [problem] = below_limits(RESULTS, {"app": {"precision@3": 0.81}})
    assert "app" in problem and "precision@3" in problem and "0.8000" in problem and "0.8100" in problem


@pytest.mark.parametrize("limits", [{"other": {"precision@3": 0.1}}, {"app": {"precision@4": 0.1}}, {}, {"app": {}}])
def test_a_limit_that_checks_nothing_is_a_problem(limits):
    assert below_limits(RESULTS, limits)


def test_the_fingerprint_follows_the_content_and_not_the_line_endings(tmp_path):
    file = tmp_path / "queries.jsonl"
    file.write_bytes(b"a\nb\n")
    first = dataset_fingerprint(tmp_path)
    file.write_bytes(b"a\r\nb\r\n")
    assert dataset_fingerprint(tmp_path) == first
    file.write_bytes(b"a\nc\n")
    assert dataset_fingerprint(tmp_path) != first


def test_an_empty_folder_has_no_fingerprint(tmp_path):
    with pytest.raises(DatasetError):
        dataset_fingerprint(tmp_path)


def test_origin_names_the_code_the_packages_and_the_models(tmp_path):
    (tmp_path / "queries.jsonl").write_text("x")
    info = origin(tmp_path, ["example/not-a-model"])
    assert re.fullmatch(r"[0-9a-f]{12}( with uncommitted changes)?|unknown", info["code"])
    assert info["packages"]["numpy"] and info["packages"]["python"]
    assert info["models"] == {"example/not-a-model": "unknown"}
    assert len(info["dataset_sha256"]) == 16
