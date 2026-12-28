"""Faithfulness of answers. The judges that need a model are tested with a fake one."""
import json
from types import SimpleNamespace

import pytest

from evaluation.answers import (LexicalJudge, LlmJudge, NliJudge, evaluate_answers, judge_quality, load_answers,
                                split_claims)
from evaluation.dataset import DatasetError

CONTEXT = ["Cause: the client was too old. Solution: Update the VPN client to version 5.2 and restart the computer."]


class FixedJudge:
    """Supports exactly the claims it is given."""
    name = "fixed"

    def __init__(self, *supported):
        self.supported = supported

    def supported_claims(self, claims, contexts):
        return [c in self.supported for c in claims]


# --- claims ---

def test_answers_are_split_into_sentences():
    assert split_claims("Install version 5.2. Then reboot!\n- Call **IT**") == [
        "Install version 5.2.", "Then reboot!", "Call IT"]


def test_html_is_removed_and_headings_are_not_claims():
    assert split_claims("<b>Solution:</b><br>Restart the <i>spooler</i> service.") == ["Restart the spooler service."]


def test_an_empty_answer_has_no_claims():
    assert split_claims(" \n ") == []


# --- judges ---

def test_lexical_judge():
    claims = ["Update the client to version 5.2.", "Update the client to version 4.8.", "Buy a bigger monitor."]
    assert LexicalJudge().supported_claims(claims, CONTEXT) == [True, False, False]


def test_nothing_is_supported_without_documents():
    assert LexicalJudge().supported_claims(["Update the client."], []) == [False]


class FakeNli:
    """Entails a claim when the last word is in the premise. Label order as in the model's settings."""
    config = SimpleNamespace(id2label={0: "contradiction", 1: "entailment", 2: "neutral"})

    def predict(self, pairs, **_):
        return [[0, 9, 0] if claim.split()[-1].strip(".") in premise else [0, 0, 9] for premise, claim in pairs]


def test_nli_judge():
    judge = NliJudge(model=FakeNli())
    assert judge.supported_claims(["Restart the computer.", "Restart the printer."], CONTEXT) == [True, False]
    assert judge.supported_claims(["Restart the computer."], []) == [False]


def test_nli_judge_rejects_numbers_that_no_document_contains():
    claims = ["Update to 5.2 and restart the computer.", "Update to 4.8 and restart the computer."]
    assert NliJudge(model=FakeNli()).supported_claims(claims, CONTEXT) == [True, False]


def llm(reply):
    return SimpleNamespace(invoke=lambda prompt: SimpleNamespace(content=reply))


def test_llm_judge_reads_the_verdicts():
    assert LlmJudge(llm("```json\n[true, false]\n```")).supported_claims(["a", "b"], CONTEXT) == [True, False]


@pytest.mark.parametrize("reply", ["I think so", "[true]", '["yes", "no"]'])
def test_an_unusable_llm_reply_is_an_error_and_not_a_score(reply):
    with pytest.raises(ValueError):
        LlmJudge(llm(reply)).supported_claims(["a", "b"], CONTEXT)


# --- scores ---

CORPUS = {"d1": {"title": "VPN", "text": "x"}}


def test_faithfulness_is_the_share_of_supported_claims():
    answers = [{"answer_id": "1", "answer": "A one. B two.", "contexts": ["d1"]},
               {"answer_id": "2", "answer": "A one.", "contexts": ["d1"]},
               {"answer_id": "3", "answer": "", "contexts": ["d1"]}]
    result = evaluate_answers(answers, CORPUS, FixedJudge("A one."))
    assert result["faithfulness"] == pytest.approx(0.75)
    assert result["fully_faithful"] == pytest.approx(0.5)
    assert result["answers_scored"] == 2 and result["answers_without_claims"] == 1
    assert result["unsupported"] == [{"answer_id": "1", "claims": ["B two."]}]


def test_the_judge_is_measured_against_the_labels():
    answers = [{"answer_id": "1", "contexts": ["d1"], "claims": [
        {"text": "good", "supported": True, "kind": "correct"},
        {"text": "good but missed", "supported": True, "kind": "correct"},
        {"text": "bad", "supported": False, "kind": "wrong"},
        {"text": "bad but missed", "supported": False, "kind": "invented"}]}]
    quality = judge_quality(evaluate_answers(answers, CORPUS, FixedJudge("good", "bad but missed")), answers)
    assert quality["accuracy"] == 0.5
    assert quality["confusion"] == {"unsupported_caught": 1, "unsupported_missed": 1, "supported_flagged": 1,
                                    "supported_accepted": 1}
    assert quality["unsupported_precision"] == 0.5
    assert quality["unsupported_recall"] == 0.5
    assert quality["correct_by_kind"] == {"correct": 0.5, "invented": 0.0, "wrong": 1.0}


def test_unlabelled_answers_say_nothing_about_the_judge():
    answers = [{"answer_id": "1", "answer": "A.", "contexts": ["d1"]}]
    assert judge_quality(evaluate_answers(answers, CORPUS, FixedJudge()), answers) is None


@pytest.mark.parametrize("change, message", [
    ({"answer_id": ""}, "answer_id"),
    ({"contexts": "d1"}, "contexts"),
    ({"contexts": ["nope"]}, "not in corpus"),
    ({"answer": None}, "answer"),
])
def test_bad_answers_are_rejected(tmp_path, change, message):
    record = {"answer_id": "1", "answer": "A.", "contexts": ["d1"], **change}
    path = tmp_path / "answers.jsonl"
    path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(DatasetError, match=message):
        load_answers(path, CORPUS)
