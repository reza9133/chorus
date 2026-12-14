"""Equivalence rules: what a validator must reproduce to agree with the leader."""

import json
import sys

import pytest

from .support import *  # noqa: F401,F403
from .test_adjudication import crew


def _referee_payload(groups, flagged=(), confidence=92, rationale="ok"):
    return {
        "groups": [{"members": members, "claim": f"claim {index}"}
                   for index, members in enumerate(groups)],
        "flagged": list(flagged),
        "confidence": confidence,
        "rationale": rationale,
    }


def _leader(direct_vm, direct_deploy, actors, model, answers, leader_payload):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    run_to_adjudication(contract, direct_vm, asker, crew(actors, answers))
    model.referee_override = json.dumps(leader_payload)
    adjudicate(contract, direct_vm, asker)
    return contract, asker


def _validator_sees(model, payload):
    model.mode = "ideal"
    model.referee_override = payload if isinstance(payload, str) else json.dumps(payload)


FIVE = ["a", "b", "c", "d", "e"]


def test_same_winners_with_different_prose_confidence_and_loser_grouping_agree(
        direct_vm, direct_deploy, actors, model):
    _leader(direct_vm, direct_deploy, actors, model, FIVE,
            _referee_payload([[1, 2, 3], [4], [5]]))
    _validator_sees(model, _referee_payload([[1, 2, 3], [4, 5]], confidence=81,
                                            rationale="a different explanation"))
    assert direct_vm.run_validator() is True


@pytest.mark.parametrize("name,payload", [
    ("fewer_winners", _referee_payload([[1, 2, 5], [3], [4]])),
    ("one_more_winner", _referee_payload([[1, 2, 3, 4], [5]])),
    ("other_winners", _referee_payload([[3, 4, 5], [1], [2]])),
    ("no_majority", _referee_payload([[1, 2], [3, 4], [5]])),
    ("inconclusive", _referee_payload([[1, 2, 3], [4], [5]], confidence=79)),
    ("flagged_winner", _referee_payload([[1, 2, 3], [4], [5]], flagged=[3])),
    ("flagged_loser", _referee_payload([[1, 2, 3], [4]], flagged=[5])),
])
def test_a_majority_leader_is_confirmed_only_by_the_same_winners_and_flags(
        direct_vm, direct_deploy, actors, model, name, payload):
    _leader(direct_vm, direct_deploy, actors, model, FIVE, _referee_payload([[1, 2, 3], [4], [5]]))
    _validator_sees(model, payload)
    assert direct_vm.run_validator() is False


def test_no_majority_agreement_ignores_how_the_losers_are_grouped(
        direct_vm, direct_deploy, actors, model):
    _leader(direct_vm, direct_deploy, actors, model, FIVE, _referee_payload([[1, 2], [3, 4], [5]]))
    _validator_sees(model, _referee_payload([[1], [2], [3], [4], [5]], confidence=99))
    assert direct_vm.run_validator() is True


@pytest.mark.parametrize("name,payload", [
    ("majority", _referee_payload([[1, 2, 3], [4], [5]])),
    ("flagged_differs", _referee_payload([[1, 2], [3, 4]], flagged=[5])),
    ("inconclusive", _referee_payload([[1, 2], [3, 4]], confidence=10)),
])
def test_a_no_majority_leader_is_not_confirmed_by_other_findings(
        direct_vm, direct_deploy, actors, model, name, payload):
    _leader(direct_vm, direct_deploy, actors, model, FIVE, _referee_payload([[1, 2], [3, 4], [5]]))
    _validator_sees(model, payload)
    assert direct_vm.run_validator() is False


def test_inconclusive_leader_agrees_with_any_inconclusive_validator_only(
        direct_vm, direct_deploy, actors, model):
    _leader(direct_vm, direct_deploy, actors, model, FIVE,
            _referee_payload([[1, 2, 3], [4], [5]], confidence=40))
    _validator_sees(model, _referee_payload([[1], [2]], confidence=70))
    assert direct_vm.run_validator() is True
    _validator_sees(model, _referee_payload([[1, 2, 3], [4], [5]], confidence=95))
    assert direct_vm.run_validator() is False


def test_failures_agree_with_failures_and_nothing_else(direct_vm, direct_deploy, actors, model):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    run_to_adjudication(contract, direct_vm, asker, crew(actors, FIVE))
    model.mode = "garbage"
    adjudicate(contract, direct_vm, asker)
    assert question_of(contract, asker)["reason"] == "malformed_or_unavailable_model_output"
    model.mode = "garbage"
    assert direct_vm.run_validator() is True      # both failed
    _validator_sees(model, _referee_payload([[1, 2, 3], [4], [5]]))
    assert direct_vm.run_validator() is False     # the validator could read it, the leader could not


def test_a_validator_that_fails_disagrees_with_a_decisive_leader(
        direct_vm, direct_deploy, actors, model):
    _leader(direct_vm, direct_deploy, actors, model, FIVE, _referee_payload([[1, 2, 3], [4], [5]]))
    model.mode = "unavailable"
    assert direct_vm.run_validator() is False
    model.mode = "garbage"
    assert direct_vm.run_validator() is False


# ----------------------------------------------------------------------------- the gate

def _gate_leader(direct_vm, direct_deploy, actors, model, **gate):
    contract = deploy(direct_vm, direct_deploy)
    model.gate_override = json.dumps({"verdict": "clear", "shape": "name", "confidence": 90,
                                      "note": "fine", **gate})
    open_question(contract, direct_vm, actors[0])
    return contract


def test_gate_agreement_ignores_shape_note_and_exact_confidence(
        direct_vm, direct_deploy, actors, model):
    _gate_leader(direct_vm, direct_deploy, actors, model)
    model.gate_override = json.dumps({"verdict": "clear", "shape": "phrase", "confidence": 71,
                                      "note": "completely different words"})
    assert direct_vm.run_validator() is True


@pytest.mark.parametrize("gate", [
    {"verdict": "subjective"}, {"verdict": "ambiguous"}, {"verdict": "not_yet_knowable"},
    {"verdict": "unsafe"}, {"confidence": 69},
])
def test_gate_validator_must_reach_the_same_outcome(direct_vm, direct_deploy, actors, model, gate):
    _gate_leader(direct_vm, direct_deploy, actors, model)
    model.gate_override = json.dumps({"verdict": "clear", "shape": "name", "confidence": 90,
                                      "note": "x", **gate})
    assert direct_vm.run_validator() is False


def test_gate_validator_failure_disagrees_with_a_clear_leader(
        direct_vm, direct_deploy, actors, model):
    _gate_leader(direct_vm, direct_deploy, actors, model)
    model.mode = "garbage"
    assert direct_vm.run_validator() is False


# ------------------------------------------------------------- pure functions, in isolation

def _module(contract):
    return sys.modules[type(contract._instance).__module__]


def test_equivalence_is_reflexive_and_symmetric_over_random_analyses(
        direct_vm, direct_deploy, actors):
    import random

    chorus = _module(deploy(direct_vm, direct_deploy))
    rng = random.Random(1234)
    results = []
    for _ in range(300):
        count = rng.randint(3, 9)
        numbers = list(range(1, count + 1))
        rng.shuffle(numbers)
        groups, flagged = [], []
        while numbers and rng.random() < 0.8:
            take = numbers[: rng.randint(1, len(numbers))]
            numbers = numbers[len(take):]
            groups.append({"members": take, "claim": "c"})
        if numbers and rng.random() < 0.5:
            flagged = numbers[:1]
        raw = {"groups": groups, "flagged": flagged, "confidence": rng.choice([10, 79, 80, 95]),
               "rationale": "r"}
        analysis = chorus._parse_referee_output(raw, count)
        assert chorus._normalize_analysis(analysis, count) == analysis  # idempotent
        outcome = chorus._decision(analysis, count)
        results.append((count, {"kind": "analysis", "outcome": outcome, "analysis": analysis}))
    for count, result in results:
        assert chorus._valid_result(result, count)
        assert chorus._equivalent(result, result, count)
    for (count_a, a), (count_b, b) in zip(results, results[1:]):
        if count_a == count_b:
            assert chorus._equivalent(a, b, count_a) == chorus._equivalent(b, a, count_a)


def test_results_with_smuggled_fields_or_wrong_outcomes_are_invalid(direct_vm, direct_deploy):
    chorus = _module(deploy(direct_vm, direct_deploy))
    analysis = chorus._parse_referee_output(
        {"groups": [{"members": [1, 2, 3], "claim": "x"}], "flagged": [], "confidence": 90,
         "rationale": "r"}, 4)
    good = {"kind": "analysis", "outcome": "majority", "analysis": analysis}
    assert chorus._valid_result(good, 4)
    assert not chorus._valid_result({**good, "outcome": "no_majority"}, 4)
    assert not chorus._valid_result({**good, "outcome": "majority", "extra": 1} | {"kind": "x"}, 4)
    assert not chorus._valid_result({**good, "analysis": {**analysis, "extra": 1}}, 4)
    assert not chorus._valid_result({**good, "extra": 1}, 4)            # a side channel
    assert not chorus._valid_result({**good, "ruling": "The capital is Sydney."}, 4)
    assert not chorus._valid_result({"kind": "failure", "reason": "x", "ruling": "y"}, 4)
    assert not chorus._valid_result({**good, "analysis": {
        **analysis, "groups": [{"members": [3, 1, 2]}]}}, 4)   # not canonical
    assert not chorus._valid_result({**good, "analysis": {**analysis, "flagged": [1]}}, 4)
    assert chorus._valid_result(good, 3)         # still well formed for three answers...
    assert not chorus._valid_result(good, 2)     # ...but answer 3 does not exist among two
    assert not chorus._valid_result({"kind": "failure"}, 4)
    assert not chorus._valid_result({"kind": "failure", "reason": ""}, 4)
    assert chorus._valid_result({"kind": "failure", "reason": "x"}, 4)
    assert not chorus._valid_result("majority", 4)
