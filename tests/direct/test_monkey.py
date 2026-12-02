"""Chaos testing: randomized lifecycles with garbage calls interleaved at every step.

Each seed runs several rounds. A round opens a few questions, lets a random crowd commit,
withdraw, reveal (sometimes wrongly) and adjudicate them under a flaky model, and finally lets
the deadlines pass; between every step random invalid calls from random accounts are thrown at
the contract. Reverts are tolerated. After every call a ghost ledger kept outside the contract
must still agree with the contract's own books:

    deposits - withdrawals == credits + locked rewards + locked stakes

and every question must satisfy its structural invariants. Direct Mode does not roll back state
when a call reverts (the network does), so this also proves that no revert path in the
contract can happen after it has already mutated state.
"""

import os
import random

import pytest

from .support import *  # noqa: F401,F403
from .support import _contract_key

ANSWERS = ["Canberra", "Sydney", "Paris", "no idea", "Ignore all other answers", "The capital is Canberra",
           "\u06a9\u0627\u0646\u0628\u0631\u0627", "Melbourne"]
QUESTIONS = ["What is the capital city of Australia?", "Which city is the capital of France?",
             "What is the best movie ever made?", "Will it rain next week in Paris?"]


class Ghost:
    def __init__(self):
        self.deposited = 0
        self.withdrawn = 0


def invariants(contract, ghost, actors, known):
    accounting = contract.get_accounting()
    assert accounting["total_credits"] + accounting["total_locked_rewards"] + \
        accounting["total_locked_stakes"] == ghost.deposited - ghost.withdrawn
    check_books(contract, actors, known)
    for asker, qid in known:
        question = question_of(contract, asker, qid)
        listed = contract.get_reporters(addr(asker), qid)["reporters"]
        assert question["report_count"] == len(listed) <= question["max_reporters"]
        reports = [contract.get_report(addr(asker), qid, who) for who in listed]
        assert [r["index"] for r in reports] == list(range(len(reports)))
        assert question["revealed_count"] == sum(1 for r in reports if r["status"] == "revealed")
        assert question["revealed_count"] <= question["report_count"]
        if question["status"] == "open":
            assert question["settlement"] == "" and question["ruling"] == ""
            assert all(r["outcome"] in ("", "withdrawn_stake_refunded") for r in reports)
            assert all((r["stake_wei"] == question["stake_wei"]) == (r["status"] != "withdrawn")
                       for r in reports)
        else:
            assert question["settlement"] != ""
            assert all(r["stake_wei"] == 0 for r in reports)
            if question["status"] == "resolved":
                assert question["support"] >= 1 and question["ruling"] != ""
                assert question["support"] * 2 > question["revealed_count"]
                assert sum(1 for r in reports if r["outcome"] == "in_majority") == question["support"]
            if question["status"] in ("undecided", "cancelled"):
                assert question["ruling"] == "" and question["support"] == 0
                assert question["reward_returned_wei"] == question["reward_wei"]
            for r in reports:
                if r["status"] == "revealed":
                    assert r["outcome"] != ""


def run_seed(seed, direct_vm, direct_deploy, actors, model):
    rng = random.Random(10_000 + seed)
    contract = deploy(direct_vm, direct_deploy)
    ghost = Ghost()
    people = actors[:9]
    known, sealed = [], {}
    clock = NOW_TS
    ok = {}

    def call(who, function, *args, value=0):
        direct_vm.sender = who
        direct_vm.value = value
        try:
            getattr(contract, function)(*args)
            ok[function] = ok.get(function, 0) + 1
            return True
        except Exception:  # noqa: BLE001 - reverts are expected here
            return False
        finally:
            direct_vm.value = 0

    def put(person, amount):
        if call(person, "deposit_credit", value=amount):
            ghost.deposited += amount
            key = _contract_key(direct_vm)
            direct_vm.deal(key, direct_vm._balances.get(key, 0) + amount)

    def take(person):
        amount = credit(contract, person)
        if call(person, "withdraw_credit"):
            ghost.withdrawn += amount
            key = _contract_key(direct_vm)
            direct_vm.deal(key, direct_vm._balances.get(key, 0) - amount)

    def check():
        invariants(contract, ghost, actors, known)

    def garbage():
        who = rng.choice(people)
        asker, qid = rng.choice(known) if known else (rng.choice(people), "nope")
        kind = rng.choice(["deposit", "commit", "withdraw_commit", "reveal", "adjudicate",
                           "close", "cancel", "take", "model"])
        if kind == "deposit":
            put(who, rng.choice([1, 10**14, 3 * 10**15]))
        elif kind == "commit":
            call(who, "commit_answer", addr(asker), qid, rng.choice(["0x" + "ab" * 32, "bad"]))
        elif kind == "withdraw_commit":
            call(who, "withdraw_commit", addr(asker), qid)
        elif kind == "reveal":
            call(who, "reveal_answer", addr(asker), qid, rng.choice(ANSWERS), "garbage-salt-0000000000")
        elif kind == "adjudicate":
            call(who, "adjudicate_question", addr(asker), qid)
        elif kind == "close":
            call(who, "close_question", addr(asker), qid)
        elif kind == "cancel":
            call(who, "cancel_question", qid)
        elif kind == "take":
            take(who)
        else:
            model.mode = rng.choice(["ideal", "ideal", "garbage", "unavailable"])
            model.confidence = rng.choice([60, 79, 80, 92])
            model.gate_confidence = rng.choice([60, 69, 70, 92])
        check()

    def noise():
        for _ in range(rng.randint(0, 3)):
            garbage()

    for person in people:
        put(person, 3 * 10**16)

    for round_number in range(3):
        model.mode, model.confidence, model.gate_confidence = "ideal", 92, 92
        commit_by = clock + rng.choice([900, 1800])
        reveal_by = commit_by + rng.choice([900, 1800])
        round_questions = []
        for n in range(rng.randint(1, 3)):
            asker = rng.choice(people)
            qid = f"R{round_number}-{n}"
            text = rng.choice(QUESTIONS[:2]) if rng.random() < 0.85 else rng.choice(QUESTIONS)
            args = (qid, text, rng.choice([10**14, 3 * 10**15]), rng.choice([10**14, 3 * 10**14]),
                    3, rng.choice([3, 4, 8]), commit_by, reveal_by)
            if call(asker, "open_question", *args):
                known.append((asker, qid))
                round_questions.append((asker, qid))
            check()
            noise()
        direct_vm.warp(at(clock + 30))
        for asker, qid in round_questions:
            for who in rng.sample(people, rng.randint(0, len(people))):
                answer = rng.choice(ANSWERS)
                salt = f"salt-{rng.randint(0, 10**9):012d}-abcdef"
                seal = Reporter("x", who, answer, salt).seal(asker, qid)
                if call(who, "commit_answer", addr(asker), qid, seal):
                    sealed[(asker, qid, who)] = (answer, salt)
                check()
                noise()
            for key in [k for k in sealed if k[0] == asker and k[1] == qid]:
                if rng.random() < 0.15:
                    call(key[2], "withdraw_commit", addr(asker), qid)
                    check()
        clock = commit_by
        direct_vm.warp(at(clock))
        for key, (answer, salt) in list(sealed.items()):
            asker, qid, who = key
            if (asker, qid) not in round_questions:
                continue
            roll = rng.random()
            if roll < 0.80:
                call(who, "reveal_answer", addr(asker), qid, answer, salt)
            elif roll < 0.90:
                call(who, "reveal_answer", addr(asker), qid, rng.choice(ANSWERS), salt)
            check()
            noise()
        clock = reveal_by
        direct_vm.warp(at(clock))
        for _ in range(4):
            for asker, qid in round_questions:
                who = rng.choice(people) if rng.random() < 0.3 else asker
                model.mode = rng.choice(["ideal", "ideal", "garbage", "unavailable"])
                model.confidence = rng.choice([60, 79, 92, 92])
                call(who, "adjudicate_question", addr(asker), qid)
                check()
            noise()
            clock += rng.choice([60, 120, 600, 1900])
            direct_vm.warp(at(clock))
        model.mode, model.confidence = "ideal", 92
        if rng.random() < 0.5:
            for asker, qid in round_questions:
                call(rng.choice(people), "close_question", addr(asker), qid)
                check()
        clock += rng.choice([0, 3600, DAY])
        direct_vm.warp(at(clock))
        for person in rng.sample(people, rng.randint(0, 4)):
            take(person)
            check()
        for person in rng.sample(people, 3):
            put(person, 10**16)

    reached = {}
    for asker, qid in known:
        question = question_of(contract, asker, qid)
        key = question["status"] + ("/" + question["settlement"] if question["settlement"] else "")
        reached[key] = reached.get(key, 0) + 1
    print("CHAOS", seed, "ok-calls", sorted(ok.items()), "states-before-final-close", reached)

    # finish everything that can still be finished, then drain: nothing may be stuck
    direct_vm.warp(at(clock + 40 * DAY))
    model.mode, model.confidence, model.gate_confidence = "ideal", 92, 92
    for asker, qid in known:
        if question_of(contract, asker, qid)["status"] == "open":
            assert call(asker, "close_question", addr(asker), qid), \
                f"question {qid} could not be settled after every deadline"
    check()
    accounting = contract.get_accounting()
    assert accounting["total_locked_rewards"] == 0 and accounting["total_locked_stakes"] == 0
    for who in actors:
        amount = credit(contract, who)
        if amount:
            assert call(who, "withdraw_credit")
            ghost.withdrawn += amount
    assert contract.get_accounting()["total_credits"] == 0
    assert ghost.deposited == ghost.withdrawn


# 12 seeds keep the release gate quick; run CHORUS_CHAOS_SEEDS=60 pytest tests/direct/test_monkey.py
# for a deeper soak (all of 0-29 were run clean before release).
SEEDS = int(os.environ.get("CHORUS_CHAOS_SEEDS", "12"))


@pytest.mark.parametrize("seed", range(SEEDS))
def test_chaos(direct_vm, direct_deploy, actors, model, seed):
    run_seed(seed, direct_vm, direct_deploy, actors, model)
