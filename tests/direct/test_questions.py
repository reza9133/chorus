"""Question parameters, cancellation and the answer lifecycle (commit, withdraw, reveal)."""

import pytest

from .support import *  # noqa: F401,F403

BASE = dict(question_id=QUESTION_ID, text=QUESTION, reward=REWARD, stake=STAKE, low=3, high=8,
            commit_by=COMMIT_BY, reveal_by=REVEAL_BY)


def _open_args(**overrides):
    args = {**BASE, **overrides}
    return (args["question_id"], args["text"], args["reward"], args["stake"], args["low"],
            args["high"], args["commit_by"], args["reveal_by"])


@pytest.mark.parametrize("overrides,message", [
    (dict(reward=MIN_REWARD - 1), "Reward below minimum"),
    (dict(stake=MIN_STAKE - 1), "Stake below minimum"),
    (dict(low=2), "Invalid reporter limits"),
    (dict(low=5, high=4), "Invalid reporter limits"),
    (dict(high=13), "Invalid reporter limits"),
    (dict(commit_by=NOW_TS + 119), "Invalid commit deadline"),
    (dict(commit_by=NOW_TS + 31 * DAY, reveal_by=NOW_TS + 31 * DAY + HOUR),
     "Invalid commit deadline"),
    (dict(reveal_by=COMMIT_BY + 119), "Invalid reveal deadline"),
    (dict(reveal_by=COMMIT_BY + 8 * DAY), "Invalid reveal deadline"),
    (dict(question_id=""), "Invalid question id"),
    (dict(question_id="has space"), "Invalid question id"),
    (dict(question_id="x" * 65), "Invalid question id"),
    (dict(question_id="-leading"), "Invalid question id"),
    (dict(text="short"), "Invalid question"),
    (dict(text="x" * 401), "Invalid question"),
    (dict(text="\u200b" * 20), "Invalid question"),
    (dict(text=" " * 30), "Invalid question"),
])
def test_open_question_validation(direct_vm, direct_deploy, actors, overrides, message):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    deposit(contract, direct_vm, asker, REWARD)
    direct_vm.sender = asker
    with direct_vm.expect_revert(message):
        contract.open_question(*_open_args(**overrides))
    assert contract.get_question_count() == 0
    assert credit(contract, asker) == REWARD


def test_limits_accept_the_boundaries(direct_vm, direct_deploy, actors):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    open_question(contract, direct_vm, asker, "edge", reward=MIN_REWARD, stake=MIN_STAKE,
                  low=3, high=12, commit_by=NOW_TS + 120, reveal_by=NOW_TS + 240)
    question = question_of(contract, asker, "edge")
    assert (question["min_reporters"], question["max_reporters"]) == (3, 12)
    open_question(contract, direct_vm, asker, "far", low=12, high=12,
                  commit_by=NOW_TS + 30 * DAY, reveal_by=NOW_TS + 30 * DAY + 7 * DAY)
    assert question_of(contract, asker, "far")["adjudicate_by"] == NOW_TS + 37 * DAY + 3 * DAY


def test_question_text_is_normalized(direct_vm, direct_deploy, actors):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    open_question(contract, direct_vm, asker, text="  What   is the\n capital\tcity of Australia? ")
    assert question_of(contract, asker)["text"] == QUESTION


def test_identifier_collisions_are_per_asker(direct_vm, direct_deploy, actors):
    contract = deploy(direct_vm, direct_deploy)
    open_question(contract, direct_vm, actors[0], "same")
    open_question(contract, direct_vm, actors[1], "same")
    assert question_of(contract, actors[0], "same")["asker"] != question_of(
        contract, actors[1], "same")["asker"]


def test_cancel_returns_the_reward_only_before_any_commit(direct_vm, direct_deploy, actors):
    contract = deploy(direct_vm, direct_deploy)
    asker, alpha, stranger = actors[0], actors[1], actors[2]
    open_question(contract, direct_vm, asker)
    direct_vm.sender = stranger
    with direct_vm.expect_revert("Question not found"):
        contract.cancel_question(QUESTION_ID)
    direct_vm.sender = asker
    contract.cancel_question(QUESTION_ID)
    question = question_of(contract, asker)
    assert question["status"] == "cancelled"
    assert question["reward_returned_wei"] == REWARD
    assert credit(contract, asker) == REWARD
    assert contract.get_accounting()["total_locked_rewards"] == 0
    with direct_vm.expect_revert("cannot be cancelled"):
        contract.cancel_question(QUESTION_ID)
    # a cancelled question takes no commits
    direct_vm.warp(at(NOW_TS + 30))
    deposit(contract, direct_vm, alpha, STAKE)
    direct_vm.sender = alpha
    with direct_vm.expect_revert("Committing is closed"):
        contract.commit_answer(addr(asker), QUESTION_ID, Reporter("a", alpha, "x").seal(asker))
    assert contract.get_record(addr(asker))["questions_cancelled"] == 1

    # with a commit on the book the question can no longer be cancelled
    open_question(contract, direct_vm, asker, "Q-002", fund=False, reward=REWARD)
    commit(contract, direct_vm, asker, Reporter("a", alpha, "x"), "Q-002")
    direct_vm.sender = asker
    with direct_vm.expect_revert("cannot be cancelled"):
        contract.cancel_question("Q-002")


# ---------------------------------------------------------------------------- commits

def _opened(direct_vm, direct_deploy, actors, **kwargs):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    open_question(contract, direct_vm, asker, **kwargs)
    direct_vm.warp(at(NOW_TS + 60))
    return contract, asker


def test_commit_locks_the_stake_and_keeps_the_answer_sealed(direct_vm, direct_deploy, actors):
    contract, asker = _opened(direct_vm, direct_deploy, actors)
    alpha = Reporter("alpha", actors[1], "Canberra")
    assert commit(contract, direct_vm, asker, alpha) == 0
    report = report_of(contract, asker, alpha)
    assert report["status"] == "committed"
    assert report["answer"] == "" and report["claim"] == ""
    assert report["stake_wei"] == STAKE
    assert credit(contract, alpha.who) == 0
    assert contract.get_accounting()["total_locked_stakes"] == STAKE
    check_books(contract, actors, [(asker, QUESTION_ID)])


def test_commit_rules(direct_vm, direct_deploy, actors):
    contract, asker = _opened(direct_vm, direct_deploy, actors, high=3)
    alpha = Reporter("alpha", actors[1], "Canberra")
    commit(contract, direct_vm, asker, alpha)
    seal = alpha.seal(asker)

    direct_vm.sender = alpha.who
    with direct_vm.expect_revert("already committed"):
        contract.commit_answer(addr(asker), QUESTION_ID, seal)

    direct_vm.sender = asker
    deposit(contract, direct_vm, asker, STAKE)
    direct_vm.sender = asker
    with direct_vm.expect_revert("Asker cannot answer own question"):
        contract.commit_answer(addr(asker), QUESTION_ID, seal)

    broke = actors[2]
    direct_vm.sender = broke
    with direct_vm.expect_revert("Insufficient available credit"):
        contract.commit_answer(addr(asker), QUESTION_ID, Reporter("b", broke, "x").seal(asker))

    deposit(contract, direct_vm, broke, STAKE)
    direct_vm.sender = broke
    for bad in ["0x1234", "nothex", "0x" + "g" * 64, "", "0x" + "a" * 65, "a" * 64]:
        with direct_vm.expect_revert("Invalid SHA-256"):
            contract.commit_answer(addr(asker), QUESTION_ID, bad)
    with direct_vm.expect_revert("Question not found"):
        contract.commit_answer(addr(asker), "missing", seal)
    # the contract lower-cases before validating, so an uppercase digest or a "0X" prefix is
    # accepted and stored as canonical lower-case "0x" hex (the reveal compares that form)
    direct_vm.sender = broke
    contract.commit_answer(addr(asker), QUESTION_ID, "0X" + "AB" * 32)
    assert report_of(contract, asker, Reporter("b", broke, "x"))["commitment"] == "0x" + "ab" * 32

    commit(contract, direct_vm, asker, Reporter("c", actors[3], "x"))
    full = actors[4]
    deposit(contract, direct_vm, full, STAKE)
    direct_vm.sender = full
    with direct_vm.expect_revert("Question is full"):
        contract.commit_answer(addr(asker), QUESTION_ID, Reporter("d", full, "x").seal(asker))


def test_commit_window_closes_exactly_at_the_deadline(direct_vm, direct_deploy, actors):
    contract, asker = _opened(direct_vm, direct_deploy, actors)
    direct_vm.warp(at(COMMIT_BY - 1))
    commit(contract, direct_vm, asker, Reporter("a", actors[1], "x"))
    direct_vm.warp(at(COMMIT_BY))
    with direct_vm.expect_revert("Committing is closed"):
        commit(contract, direct_vm, asker, Reporter("b", actors[2], "x"))


def test_withdraw_commit_refunds_but_keeps_the_slot(direct_vm, direct_deploy, actors):
    contract, asker = _opened(direct_vm, direct_deploy, actors, high=3)
    alpha = Reporter("alpha", actors[1], "Canberra")
    commit(contract, direct_vm, asker, alpha)
    direct_vm.sender = alpha.who
    contract.withdraw_commit(addr(asker), QUESTION_ID)
    report = report_of(contract, asker, alpha)
    assert report["status"] == "withdrawn" and report["outcome"] == "withdrawn_stake_refunded"
    assert credit(contract, alpha.who) == STAKE
    assert contract.get_accounting()["total_locked_stakes"] == 0
    with direct_vm.expect_revert("No sealed answer to withdraw"):
        contract.withdraw_commit(addr(asker), QUESTION_ID)
    # the slot stays used and cannot be committed again
    with direct_vm.expect_revert("already committed"):
        contract.commit_answer(addr(asker), QUESTION_ID, alpha.seal(asker))
    assert question_of(contract, asker)["report_count"] == 1
    # a stranger has nothing to withdraw
    direct_vm.sender = actors[5]
    with direct_vm.expect_revert("No sealed answer to withdraw"):
        contract.withdraw_commit(addr(asker), QUESTION_ID)
    direct_vm.warp(at(COMMIT_BY - 1))
    check_books(contract, actors, [(asker, QUESTION_ID)])
    assert contract.get_record(addr(alpha.who))["answers_withdrawn"] == 1


def test_withdraw_is_closed_after_the_commit_window(direct_vm, direct_deploy, actors):
    contract, asker = _opened(direct_vm, direct_deploy, actors)
    alpha = Reporter("alpha", actors[1], "Canberra")
    commit(contract, direct_vm, asker, alpha)
    direct_vm.warp(at(COMMIT_BY))
    direct_vm.sender = alpha.who
    with direct_vm.expect_revert("Committing is closed"):
        contract.withdraw_commit(addr(asker), QUESTION_ID)


# ---------------------------------------------------------------------------- reveals

def test_reveal_matches_the_commitment_and_exposes_the_answer(direct_vm, direct_deploy, actors):
    contract, asker = _opened(direct_vm, direct_deploy, actors)
    alpha = Reporter("alpha", actors[1], "Canberra")
    commit(contract, direct_vm, asker, alpha)
    direct_vm.warp(at(COMMIT_BY))
    reveal(contract, direct_vm, asker, alpha)
    report = report_of(contract, asker, alpha)
    assert report["status"] == "revealed" and report["answer"] == "Canberra"
    assert report["revealed_at"] == COMMIT_BY
    assert question_of(contract, asker)["revealed_count"] == 1
    with direct_vm.expect_revert("No sealed answer to reveal"):
        reveal(contract, direct_vm, asker, alpha)
    assert contract.get_record(addr(alpha.who))["answers_revealed"] == 1


def test_reveal_normalizes_whitespace_the_same_way_as_the_client(direct_vm, direct_deploy, actors):
    contract, asker = _opened(direct_vm, direct_deploy, actors)
    alpha = Reporter("alpha", actors[1], "  It   is\tCanberra \n")
    commit(contract, direct_vm, asker, alpha)
    direct_vm.warp(at(COMMIT_BY))
    reveal(contract, direct_vm, asker, alpha)
    assert report_of(contract, asker, alpha)["answer"] == "It is Canberra"


def test_reveal_rejects_every_mismatch(direct_vm, direct_deploy, actors):
    contract, asker = _opened(direct_vm, direct_deploy, actors)
    alpha = Reporter("alpha", actors[1], "Canberra")
    commit(contract, direct_vm, asker, alpha)
    direct_vm.warp(at(COMMIT_BY))
    for overrides in [
        dict(answer="Sydney"), dict(answer="canberra"), dict(answer="Canberra."),
        dict(salt="a" * 40), dict(salt=alpha.salt + "x"),
    ]:
        with direct_vm.expect_revert("does not match"):
            reveal(contract, direct_vm, asker, alpha, **overrides)
    for salt in ["short", "has space in it 1234567", "x" * 65, ""]:
        with direct_vm.expect_revert("Invalid salt"):
            reveal(contract, direct_vm, asker, alpha, salt=salt)
    for answer in ["", "   ", "\u200b", "x" * 241]:
        with direct_vm.expect_revert("Invalid answer"):
            reveal(contract, direct_vm, asker, alpha, answer=answer)
    assert report_of(contract, asker, alpha)["status"] == "committed"
    reveal(contract, direct_vm, asker, alpha)
    assert report_of(contract, asker, alpha)["status"] == "revealed"


def test_a_commitment_cannot_be_replayed_by_another_reporter_or_question(
        direct_vm, direct_deploy, actors):
    contract, asker = _opened(direct_vm, direct_deploy, actors)
    alpha = Reporter("alpha", actors[1], "Canberra")
    commit(contract, direct_vm, asker, alpha)
    copycat = Reporter("copy", actors[2], "Canberra", salt=alpha.salt)
    deposit(contract, direct_vm, copycat.who, STAKE)
    direct_vm.sender = copycat.who
    # the copycat tries to reuse alpha's commitment string verbatim
    contract.commit_answer(addr(asker), QUESTION_ID, alpha.seal(asker))
    direct_vm.warp(at(COMMIT_BY))
    with direct_vm.expect_revert("does not match"):
        reveal(contract, direct_vm, asker, copycat)
    # a commitment for another question id does not match either
    other = Reporter("other", actors[3], "Canberra")
    deposit(contract, direct_vm, other.who, STAKE)
    direct_vm.warp(at(NOW_TS + 90))
    open_question(contract, direct_vm, asker, "Q-002", commit_by=COMMIT_BY + 600,
                  reveal_by=REVEAL_BY + 600)
    direct_vm.sender = other.who
    contract.commit_answer(addr(asker), "Q-002", other.seal(asker, QUESTION_ID))
    direct_vm.warp(at(COMMIT_BY + 600))
    with direct_vm.expect_revert("does not match"):
        reveal(contract, direct_vm, asker, other, "Q-002")


def test_reveal_window_boundaries(direct_vm, direct_deploy, actors):
    contract, asker = _opened(direct_vm, direct_deploy, actors)
    alpha = Reporter("alpha", actors[1], "Canberra")
    bravo = Reporter("bravo", actors[2], "Canberra")
    commit(contract, direct_vm, asker, alpha)
    commit(contract, direct_vm, asker, bravo)
    direct_vm.warp(at(COMMIT_BY - 1))
    with direct_vm.expect_revert("Reveal window is not open"):
        reveal(contract, direct_vm, asker, alpha)
    direct_vm.warp(at(REVEAL_BY - 1))
    reveal(contract, direct_vm, asker, alpha)
    direct_vm.warp(at(REVEAL_BY))
    with direct_vm.expect_revert("Reveal window is not open"):
        reveal(contract, direct_vm, asker, bravo)


def test_stranger_cannot_reveal(direct_vm, direct_deploy, actors):
    contract, asker = _opened(direct_vm, direct_deploy, actors)
    commit(contract, direct_vm, asker, Reporter("alpha", actors[1], "Canberra"))
    direct_vm.warp(at(COMMIT_BY))
    with direct_vm.expect_revert("No sealed answer to reveal"):
        reveal(contract, direct_vm, asker, Reporter("x", actors[2], "Canberra"))
