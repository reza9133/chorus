"""Read API: pagination, bundles, rulings, info and records."""


from .support import *  # noqa: F401,F403
from .test_adjudication import crew


def test_list_questions_is_newest_first_and_paginates(direct_vm, direct_deploy, actors):
    contract = deploy(direct_vm, direct_deploy)
    for n in range(5):
        direct_vm.warp(at(NOW_TS + n * 10))
        open_question(contract, direct_vm, actors[n % 2], f"Q-{n}", commit_by=NOW_TS + HOUR + n,
                      reveal_by=NOW_TS + 2 * HOUR + n)
    assert contract.get_question_count() == 5
    page = contract.list_questions(0, 2)
    assert page["total"] == 5 and page["has_more"] is True
    assert [e["question_id"] for e in page["entries"]] == ["Q-4", "Q-3"]
    page = contract.list_questions(2, 2)
    assert [e["question_id"] for e in page["entries"]] == ["Q-2", "Q-1"] and page["has_more"]
    page = contract.list_questions(4, 5)
    assert [e["question_id"] for e in page["entries"]] == ["Q-0"] and page["has_more"] is False
    assert contract.list_questions(5, 5)["entries"] == []
    assert contract.list_questions(99, 5) == {"total": 5, "offset": 99, "entries": [],
                                              "has_more": False}
    assert contract.list_questions(0, 0)["entries"] == []
    entry = contract.list_questions(0, 1)["entries"][0]
    assert entry["asker"].lower() == addr(actors[0]).lower()
    assert entry["status"] == "open" and entry["reward_wei"] == REWARD


def test_page_size_is_capped(direct_vm, direct_deploy, actors):
    contract = deploy(direct_vm, direct_deploy)
    for n in range(23):
        open_question(contract, direct_vm, actors[n % 3], f"Q-{n}")
    page = contract.list_questions(0, 1000)
    assert len(page["entries"]) == 20 and page["has_more"] is True


def test_rejected_questions_never_enter_the_index(direct_vm, direct_deploy, actors):
    contract = deploy(direct_vm, direct_deploy)
    deposit(contract, direct_vm, actors[0], REWARD)
    direct_vm.sender = actors[0]
    with direct_vm.expect_revert("rejected"):
        contract.open_question("bad", "What is the best song ever written?", REWARD, STAKE, 3, 8,
                               COMMIT_BY, REVEAL_BY)
    assert contract.get_question_count() == 0 and contract.list_questions(0, 5)["entries"] == []


def test_get_ruling_for_each_lifecycle_state(direct_vm, direct_deploy, actors, model):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    open_question(contract, direct_vm, asker)
    ruling = contract.get_ruling(addr(asker), QUESTION_ID)
    assert ruling["status"] == "open" and ruling["resolved"] is False and ruling["ruling"] == ""
    direct_vm.warp(at(NOW_TS + 30))
    reporters = crew(actors, ["Canberra", "Canberra", "Canberra", "Sydney"])
    for r in reporters:
        commit(contract, direct_vm, asker, r)
    direct_vm.warp(at(COMMIT_BY))
    for r in reporters:
        reveal(contract, direct_vm, asker, r)
    direct_vm.warp(at(REVEAL_BY))
    adjudicate(contract, direct_vm, asker)
    ruling = contract.get_ruling(addr(asker), QUESTION_ID)
    assert ruling == {
        "status": "resolved", "settlement": "majority_ruling", "resolved": True,
        "ruling": "Canberra", "support": 3, "revealed": 4,
        "question": QUESTION,
    }


def test_get_ruling_never_claims_a_ruling_for_an_undecided_question(
        direct_vm, direct_deploy, actors, model):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    reporters = crew(actors, ["Paris", "Lyon", "Marseille"])
    run_to_adjudication(contract, direct_vm, asker, reporters, text="Which city is the capital of France?")
    adjudicate(contract, direct_vm, asker)
    ruling = contract.get_ruling(addr(asker), QUESTION_ID)
    assert ruling["resolved"] is False and ruling["ruling"] == "" and ruling["support"] == 0
    assert ruling["status"] == "undecided"


def test_bundle_tally_lists_groups_in_order(direct_vm, direct_deploy, actors, model):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    reporters = crew(actors, ["Canberra", "Sydney", "Canberra", "Canberra", "Melbourne"])
    run_to_adjudication(contract, direct_vm, asker, reporters)
    bundle = contract.get_question_bundle(addr(asker), QUESTION_ID)
    assert bundle["tally"] == []   # nothing adjudicated yet
    adjudicate(contract, direct_vm, asker)
    bundle = contract.get_question_bundle(addr(asker), QUESTION_ID)
    sizes = [len(t["members"]) for t in bundle["tally"]]
    assert sizes == [3, 1, 1] and [t["group"] for t in bundle["tally"]] == [1, 2, 3]
    assert [m.lower() for m in bundle["tally"][0]["members"]] == [
        addr(reporters[i].who).lower() for i in (0, 2, 3)]
    assert len(bundle["reports"]) == 5


def test_reporters_listing_follows_commit_order(direct_vm, direct_deploy, actors):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    open_question(contract, direct_vm, asker)
    direct_vm.warp(at(NOW_TS + 30))
    reporters = crew(actors, ["a", "b", "c"])
    for r in reversed(reporters):
        commit(contract, direct_vm, asker, r)
    listed = [x.lower() for x in contract.get_reporters(addr(asker), QUESTION_ID)["reporters"]]
    assert listed == [addr(r.who).lower() for r in reversed(reporters)]


def test_unknown_lookups_revert(direct_vm, direct_deploy, actors):
    contract = deploy(direct_vm, direct_deploy)
    asker = actors[0]
    open_question(contract, direct_vm, asker)
    for call in (
        lambda: contract.get_question(addr(asker), "nope"),
        lambda: contract.get_report(addr(asker), QUESTION_ID, addr(actors[1])),
        lambda: contract.get_ruling(addr(actors[1]), QUESTION_ID),
        lambda: contract.get_reporters(addr(asker), "nope"),
        lambda: contract.get_question_bundle(addr(asker), "nope"),
    ):
        with direct_vm.expect_revert("not found"):
            call()
    for call in (lambda: contract.get_question("garbage", QUESTION_ID),
                 lambda: contract.get_available_credit("garbage"),
                 lambda: contract.get_record("0x" + "0" * 40)):
        with direct_vm.expect_revert():
            call()


def test_info_describes_the_ai_roles_and_the_rules(direct_vm, direct_deploy):
    info = deploy(direct_vm, direct_deploy).get_info()
    assert info["name"] == "Chorus" and info["version"] == "1.1.0"
    assert len(info["ai_roles"]) == 4
    assert {"semantic_gate", "semantic_clustering", "injection_screen", "ruling_oracle",
            "deterministic_ruling"} <= set(info["features"])
    assert "deterministic" in info["ai_roles"][3] and "no model-written claim" in info[
        "equivalence_rule"]
    assert info["min_reporters_floor"] == 3 and info["max_reporters_limit"] == 12
    assert "strictly more than half" in info["majority_rule"]
    assert info["minimum_confidence"] == 80 and info["minimum_gate_confidence"] == 70


def test_a_fresh_record_is_all_zero(direct_vm, direct_deploy, actors):
    record = deploy(direct_vm, direct_deploy).get_record(addr(actors[3]))
    assert all(value == 0 for key, value in record.items() if key != "owner")


def test_deposit_and_credit_rules(direct_vm, direct_deploy, actors):
    contract = deploy(direct_vm, direct_deploy)
    direct_vm.sender = actors[0]
    direct_vm.value = 0
    with direct_vm.expect_revert("Deposit must be positive"):
        contract.deposit_credit()
    deposit(contract, direct_vm, actors[0], 123)
    deposit(contract, direct_vm, actors[0], 877)
    assert credit(contract, actors[0]) == 1000 and credit(contract, actors[1]) == 0
    assert contract.get_accounting()["total_credits"] == 1000
    assert contract.get_accounting()["solvent"] is True
