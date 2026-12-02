"""Money: exact payouts, remainders, forfeits, no-ruling refunds and the close path."""

from .support import *  # noqa: F401,F403
from .test_adjudication import crew


def test_winners_split_reward_and_every_forfeit(direct_vm, direct_deploy, actors, model):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    reporters = crew(actors, ["Canberra", "Canberra", "Canberra", "Sydney", "no idea"])
    open_question(contract, direct_vm, asker)
    direct_vm.warp(at(NOW_TS + 60))
    for r in reporters + [Reporter("ghost", actors[8], "Canberra")]:
        commit(contract, direct_vm, asker, r)
    direct_vm.warp(at(COMMIT_BY))
    for r in reporters:
        reveal(contract, direct_vm, asker, r)  # the ghost never reveals
    direct_vm.warp(at(REVEAL_BY))
    adjudicate(contract, direct_vm, asker)
    question = question_of(contract, asker)
    forfeited = 3 * STAKE  # outvoted + non-answer + ghost
    assert question["forfeited_wei"] == forfeited
    share = (REWARD + forfeited) // 3
    for r in reporters[:3]:
        assert credit(contract, r.who) == STAKE + share
    for r in reporters[3:]:
        assert credit(contract, r.who) == 0
    assert credit(contract, actors[8]) == 0
    assert credit(contract, asker) == 0
    assert contract.get_accounting()["total_locked_stakes"] == 0
    assert contract.get_accounting()["total_locked_rewards"] == 0
    check_books(contract, actors, [(asker, QUESTION_ID)])


def test_remainder_goes_to_the_earliest_winner_and_nothing_is_lost(
        direct_vm, direct_deploy, actors, model):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    reward, stake = MIN_REWARD + 2, MIN_STAKE + 1   # deliberately indivisible by 3
    reporters = crew(actors, ["Canberra", "Canberra", "Canberra", "Sydney"])
    run_to_adjudication(contract, direct_vm, asker, reporters, reward=reward, stake=stake)
    adjudicate(contract, direct_vm, asker)
    pool = reward + stake  # one loser
    share, remainder = divmod(pool, 3)
    assert remainder != 0
    credits = [credit(contract, r.who) for r in reporters[:3]]
    assert credits == [stake + share + remainder, stake + share, stake + share]
    assert sum(credits) == reward + 4 * stake
    assert contract.get_accounting()["total_credits"] == reward + 4 * stake


def test_no_ruling_refunds_everyone_and_shares_only_the_unrevealed_stake(
        direct_vm, direct_deploy, actors, model):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    reporters = crew(actors, ["Paris", "Lyon", "Marseille", "Paris"])
    open_question(contract, direct_vm, asker, text="Which city is the capital of France?")
    direct_vm.warp(at(NOW_TS + 60))
    for r in reporters:
        commit(contract, direct_vm, asker, r)
    direct_vm.warp(at(COMMIT_BY))
    for r in reporters[:3]:
        reveal(contract, direct_vm, asker, r)  # reporters[3] stays sealed
    direct_vm.warp(at(REVEAL_BY))
    adjudicate(contract, direct_vm, asker)
    question = question_of(contract, asker)
    assert question["settlement"] == "no_majority" and question["forfeited_wei"] == STAKE
    share, remainder = divmod(STAKE, 3)
    assert [credit(contract, r.who) for r in reporters[:3]] == [
        STAKE + share + remainder, STAKE + share, STAKE + share]
    assert credit(contract, reporters[3].who) == 0
    assert credit(contract, asker) == REWARD
    assert report_of(contract, asker, reporters[3])["outcome"] == "unrevealed_stake_forfeited"
    check_books(contract, actors, [(asker, QUESTION_ID)])


def test_quorum_failure_with_no_reveals_returns_everything_to_the_asker(
        direct_vm, direct_deploy, actors, model):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    reporters = crew(actors, ["Canberra"] * 3)
    run_to_adjudication(contract, direct_vm, asker, reporters, reveal_all=False)
    direct_vm.warp(at(REVEAL_BY - 1))   # run_to_adjudication already stands at REVEAL_BY
    with direct_vm.expect_revert("Reveal window has not closed"):
        close(contract, direct_vm, actors[9], asker)
    direct_vm.warp(at(REVEAL_BY))
    close(contract, direct_vm, actors[9], asker)   # permissionless
    question = question_of(contract, asker)
    assert question["status"] == "undecided" and question["settlement"] == "quorum_not_reached"
    assert credit(contract, asker) == REWARD + 3 * STAKE   # no honest reporter to compensate
    assert all(credit(contract, r.who) == 0 for r in reporters)
    assert model.count("referee") == 0
    check_books(contract, actors, [(asker, QUESTION_ID)])


def test_quorum_failure_compensates_the_reporters_who_did_reveal(
        direct_vm, direct_deploy, actors, model):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    reporters = crew(actors, ["Canberra"] * 4)
    run_to_adjudication(contract, direct_vm, asker, reporters, reveal_all=False)
    direct_vm.warp(at(COMMIT_BY))
    reveal(contract, direct_vm, asker, reporters[0])
    reveal(contract, direct_vm, asker, reporters[1])
    direct_vm.warp(at(REVEAL_BY))
    close(contract, direct_vm, actors[9], asker)
    assert question_of(contract, asker)["settlement"] == "quorum_not_reached"
    assert credit(contract, reporters[0].who) == STAKE + STAKE   # two forfeits shared by two
    assert credit(contract, reporters[1].who) == STAKE + STAKE
    assert credit(contract, asker) == REWARD
    check_books(contract, actors, [(asker, QUESTION_ID)])


def test_all_withdrawn_leaves_the_reward_with_the_asker(direct_vm, direct_deploy, actors, model):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    open_question(contract, direct_vm, asker)
    direct_vm.warp(at(NOW_TS + 60))
    reporters = crew(actors, ["x", "y", "z"])
    for r in reporters:
        commit(contract, direct_vm, asker, r)
        direct_vm.sender = r.who
        contract.withdraw_commit(addr(asker), QUESTION_ID)
    direct_vm.warp(at(REVEAL_BY))
    close(contract, direct_vm, actors[9], asker)
    assert credit(contract, asker) == REWARD
    assert [credit(contract, r.who) for r in reporters] == [STAKE] * 3
    assert question_of(contract, asker)["forfeited_wei"] == 0
    check_books(contract, actors, [(asker, QUESTION_ID)])


def test_close_is_refused_while_adjudication_is_still_possible(direct_vm, direct_deploy, actors):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    reporters = crew(actors, ["Canberra"] * 3)
    run_to_adjudication(contract, direct_vm, asker, reporters)
    with direct_vm.expect_revert("Adjudication is still possible"):
        close(contract, direct_vm, actors[9], asker)
    direct_vm.warp(at(ADJUDICATE_BY - 1))
    with direct_vm.expect_revert("Adjudication is still possible"):
        close(contract, direct_vm, actors[9], asker)
    direct_vm.warp(at(ADJUDICATE_BY))
    close(contract, direct_vm, actors[9], asker)
    assert question_of(contract, asker)["settlement"] == "adjudication_deadline_passed"
    check_books(contract, actors, [(asker, QUESTION_ID)])


def test_withdrawal_pays_out_the_exact_credit_once(direct_vm, direct_deploy, actors, model):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    reporters = crew(actors, ["Canberra", "Canberra", "Canberra", "Sydney"])
    run_to_adjudication(contract, direct_vm, asker, reporters)
    adjudicate(contract, direct_vm, asker)
    winner = reporters[0].who
    expected = credit(contract, winner)
    assert expected > 0
    direct_vm.sender = actors[9]
    with direct_vm.expect_revert("No available credit"):
        contract.withdraw_credit()
    direct_vm.sender = winner
    contract.withdraw_credit()
    assert credit(contract, winner) == 0
    assert contract.get_accounting()["total_credits"] == credit(contract, reporters[1].who) \
        + credit(contract, reporters[2].who)
    with direct_vm.expect_revert("No available credit"):
        contract.withdraw_credit()


def test_credit_is_reusable_for_the_next_question(direct_vm, direct_deploy, actors, model):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    reporters = crew(actors, ["Canberra", "Canberra", "Canberra", "Sydney"])
    run_to_adjudication(contract, direct_vm, asker, reporters)
    adjudicate(contract, direct_vm, asker)
    winner = reporters[0]
    gained = credit(contract, winner.who)
    # the winner immediately uses winnings as a stake on another question
    direct_vm.warp(at(REVEAL_BY + 10))
    open_question(contract, direct_vm, actors[9], "Q-002", commit_by=REVEAL_BY + HOUR,
                  reveal_by=REVEAL_BY + 2 * HOUR)
    direct_vm.sender = winner.who
    contract.commit_answer(addr(actors[9]), "Q-002", winner.seal(actors[9], "Q-002"))
    assert credit(contract, winner.who) == gained - STAKE


def test_records_track_both_roles_and_the_majority_rate(direct_vm, direct_deploy, actors, model):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    reporters = crew(actors, ["Canberra", "Canberra", "Canberra", "Sydney"])
    run_to_adjudication(contract, direct_vm, asker, reporters)
    adjudicate(contract, direct_vm, asker)
    winner = contract.get_record(addr(reporters[0].who))
    loser = contract.get_record(addr(reporters[3].who))
    boss = contract.get_record(addr(asker))
    assert (winner["answers_committed"], winner["answers_revealed"], winner["in_majority"]) == (1, 1, 1)
    assert winner["majority_rate_bps"] == 10000
    assert winner["earned_wei"] == (REWARD + STAKE) // 3 + ((REWARD + STAKE) % 3)
    assert (loser["outvoted"], loser["forfeited_wei"], loser["majority_rate_bps"]) == (1, STAKE, 0)
    assert (boss["questions_asked"], boss["questions_resolved"], boss["reward_escrowed_wei"]) == (
        1, 1, REWARD)
    assert contract.get_record(addr(actors[9]))["majority_rate_bps"] == 0
    assert contract.get_record(addr(actors[9]))["questions_asked"] == 0
