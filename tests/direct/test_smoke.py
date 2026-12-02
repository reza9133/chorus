from .support import *  # noqa: F401,F403


def test_full_happy_path(direct_vm, direct_deploy, actors, model):
    contract = deploy(direct_vm, direct_deploy)
    asker, alpha, bravo, charlie, delta, echo = actors[:6]
    reporters = [
        Reporter("alpha", alpha, "Canberra"),
        Reporter("bravo", bravo, "The capital of Australia is Canberra."),
        Reporter("charlie", charlie, "\u06a9\u0627\u0646\u0628\u0631\u0627"),
        Reporter("delta", delta, "Sydney"),
    ]
    run_to_adjudication(contract, direct_vm, asker, reporters)
    adjudicate(contract, direct_vm, asker)
    question = question_of(contract, asker)
    print(question)
    assert question["status"] == "resolved"
    assert question["support"] == 3
    assert "Canberra" in question["ruling"]
    for r in reporters:
        print(r.name, report_of(contract, asker, r))
    check_books(contract, actors, [(asker, QUESTION_ID)])
