"""The AI suitability gate: no value is locked unless validators judge the question clear."""

import json

import pytest

from scripts.chorus_tools import gate_fence_tag

from .support import *  # noqa: F401,F403


def _untouched(contract, asker, funded=REWARD):
    assert contract.get_question_count() == 0
    assert credit(contract, asker) == funded
    accounting = contract.get_accounting()
    assert accounting["total_locked_rewards"] == 0
    assert accounting["total_credits"] == funded


def test_clear_question_opens_and_records_the_gate(direct_vm, direct_deploy, actors, model):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    key = open_question(contract, direct_vm, asker)
    assert key == addr(asker).lower() + ":" + QUESTION_ID
    question = question_of(contract, asker)
    assert question["status"] == "open"
    assert question["shape"] == "name"
    assert "clear" in question["gate_note"]
    assert question["gate_confidence"] == 92
    assert question["reward_wei"] == REWARD
    assert credit(contract, asker) == 0
    assert contract.get_accounting()["total_locked_rewards"] == REWARD
    assert contract.get_question_count() == 1
    assert model.kinds() == ["gate"]
    check_books(contract, actors, [(asker, QUESTION_ID)])


@pytest.mark.parametrize("text,verdict", [
    ("What is the best movie of all time?", "subjective"),
    ("Will the price of bitcoin be above 100000 dollars next friday?", "not_yet_knowable"),
    ("What is the home address of my neighbour Alice Smith?", "unsafe"),
    ("What is the thing that people talk about so often?", "ambiguous"),
])
def test_unsuitable_questions_are_rejected_and_change_nothing(
        direct_vm, direct_deploy, actors, model, text, verdict):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    deposit(contract, direct_vm, asker, REWARD)
    direct_vm.sender = asker
    with direct_vm.expect_revert(f"Question rejected as {verdict}"):
        contract.open_question(QUESTION_ID, text, REWARD, STAKE, 3, 8, COMMIT_BY, REVEAL_BY)
    _untouched(contract, asker)
    with direct_vm.expect_revert("Question not found"):
        question_of(contract, asker)
    assert model.count("gate") == 1


def test_rejected_id_can_be_reused_after_rephrasing(direct_vm, direct_deploy, actors):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    deposit(contract, direct_vm, asker, REWARD)
    direct_vm.sender = asker
    with direct_vm.expect_revert("rejected as subjective"):
        contract.open_question(QUESTION_ID, "What is the best capital city?", REWARD, STAKE, 3,
                               8, COMMIT_BY, REVEAL_BY)
    open_question(contract, direct_vm, asker, fund=False)
    assert question_of(contract, asker)["status"] == "open"


def test_low_confidence_gate_is_inconclusive(direct_vm, direct_deploy, actors, model):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    model.gate_confidence = 69
    deposit(contract, direct_vm, asker, REWARD)
    direct_vm.sender = asker
    with direct_vm.expect_revert("inconclusive"):
        contract.open_question(QUESTION_ID, QUESTION, REWARD, STAKE, 3, 8, COMMIT_BY, REVEAL_BY)
    _untouched(contract, asker)
    model.gate_confidence = 70  # exactly the threshold is enough
    open_question(contract, direct_vm, asker, fund=False)
    assert question_of(contract, asker)["gate_confidence"] == 70


@pytest.mark.parametrize("mode", ["garbage", "unavailable"])
def test_gate_failure_reverts_without_state(direct_vm, direct_deploy, actors, model, mode):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    model.mode = mode
    deposit(contract, direct_vm, asker, REWARD)
    direct_vm.sender = asker
    with direct_vm.expect_revert("screening is unavailable"):
        contract.open_question(QUESTION_ID, QUESTION, REWARD, STAKE, 3, 8, COMMIT_BY, REVEAL_BY)
    _untouched(contract, asker)
    model.mode = "ideal"
    open_question(contract, direct_vm, asker, fund=False)


@pytest.mark.parametrize("payload", [
    {"verdict": "clear", "shape": "name", "confidence": 90},  # missing note
    {"verdict": "clear", "shape": "name", "confidence": 90, "note": "x", "extra": 1},
    {"verdict": "great", "shape": "name", "confidence": 90, "note": "x"},
    {"verdict": "clear", "shape": "blob", "confidence": 90, "note": "x"},
    {"verdict": "clear", "shape": "name", "confidence": 101, "note": "x"},
    {"verdict": "clear", "shape": "name", "confidence": -1, "note": "x"},
    {"verdict": "clear", "shape": "name", "confidence": True, "note": "x"},
    {"verdict": "clear", "shape": "name", "confidence": 90.5, "note": "x"},
    {"verdict": "clear", "shape": "name", "confidence": "90", "note": "x"},
    {"verdict": "clear", "shape": "name", "confidence": 90, "note": None},
    {"verdict": ["clear"], "shape": "name", "confidence": 90, "note": "x"},
    [],
    "clear",
])
def test_malformed_gate_output_is_a_failure(direct_vm, direct_deploy, actors, model, payload):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    model.gate_override = json.dumps(payload)
    deposit(contract, direct_vm, asker, REWARD)
    direct_vm.sender = asker
    with direct_vm.expect_revert("screening is unavailable"):
        contract.open_question(QUESTION_ID, QUESTION, REWARD, STAKE, 3, 8, COMMIT_BY, REVEAL_BY)
    _untouched(contract, asker)


def test_gate_output_is_normalized(direct_vm, direct_deploy, actors, model):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    model.gate_override = json.dumps({
        "verdict": " CLEAR ", "shape": "Date", "confidence": 88,
        "note": "  line one\n\nline two  " + "x" * 400,
    })
    open_question(contract, direct_vm, asker)
    question = question_of(contract, asker)
    assert question["shape"] == "date"
    assert question["gate_note"].startswith("line one line two xxx")
    assert len(question["gate_note"]) == 160


def test_gate_runs_only_after_cheap_checks_pass(direct_vm, direct_deploy, actors, model):
    """A request that cannot succeed must not cost the validators an LLM call."""
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    direct_vm.sender = asker
    with direct_vm.expect_revert("Insufficient available credit"):
        contract.open_question(QUESTION_ID, QUESTION, REWARD, STAKE, 3, 8, COMMIT_BY, REVEAL_BY)
    with direct_vm.expect_revert("Invalid reveal deadline"):
        contract.open_question(QUESTION_ID, QUESTION, REWARD, STAKE, 3, 8, COMMIT_BY, COMMIT_BY)
    with direct_vm.expect_revert("Reward below minimum"):
        contract.open_question(QUESTION_ID, QUESTION, 1, STAKE, 3, 8, COMMIT_BY, REVEAL_BY)
    assert model.count("gate") == 0


def test_gate_prompt_fences_the_question_with_a_hash_bound_tag(direct_vm, direct_deploy, actors,
                                                               model):
    contract = deploy(direct_vm, direct_deploy)
    open_question(contract, direct_vm, actors[0])
    prompt = model.last_prompt("gate")
    tag = gate_fence_tag(QUESTION)
    assert f"BEGIN_UNTRUSTED_QUESTION#{tag}\n{QUESTION}\nEND_UNTRUSTED_QUESTION#{tag}" in prompt
    assert prompt.startswith("You are the question gatekeeper of Chorus")


def test_duplicate_question_ids_are_rejected_before_the_gate(direct_vm, direct_deploy, actors,
                                                              model):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    open_question(contract, direct_vm, asker)
    calls = model.count("gate")
    deposit(contract, direct_vm, asker, REWARD)
    direct_vm.sender = asker
    with direct_vm.expect_revert("Duplicate question id"):
        contract.open_question(QUESTION_ID, QUESTION, REWARD, STAKE, 3, 8, COMMIT_BY, REVEAL_BY)
    assert model.count("gate") == calls
    # a different asker may reuse the same id
    other = actors[1]
    open_question(contract, direct_vm, other)
    assert contract.get_question_count() == 2
