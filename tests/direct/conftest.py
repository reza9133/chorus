import hashlib

import pytest

from .fake_model import FakeModel

EXTRA_ACCOUNT_BALANCE = 10**21  # 1000 GEN: far more than any test deposits plus v0.6 tx fees


@pytest.fixture
def actors(direct_accounts, direct_vm):
    """Ten framework accounts plus twelve funded deterministic extras for capacity tests.

    genlayer-test 0.30.0 charges transaction fees against the sender's native balance and only
    the ten framework accounts start funded, so the ``chorus-extra-*`` accounts are funded here.
    """
    extra = [hashlib.sha256(f"chorus-extra-{i}".encode()).digest()[:20] for i in range(12)]
    for account in extra:
        direct_vm.deal(account, EXTRA_ACCOUNT_BALANCE)
    return list(direct_accounts) + extra


@pytest.fixture(autouse=True)
def _closures_must_pickle(direct_vm):
    """On the network the leader and validator closures are pickled and shipped to validators.

    Direct Mode skips that unless asked, so a closure that captured something unpicklable (an
    open storage proxy, ``self``) would pass every offline test and fail only live.
    """
    direct_vm.check_pickling = True
    yield


@pytest.fixture
def model():
    return FakeModel()


@pytest.fixture(autouse=True)
def _llm_answers_arrive_as_text(monkeypatch, model):
    """Deliver model answers as text, exactly as GenVM v0.4 does on the network.

    With ``response_format="json"`` the v0.4 SDK receives the answer as a JSON *string* and
    parses it itself. genlayer-test 0.30.0 pre-parses JSON mocks into a dict, which the SDK
    rejects, so explicit ``mock_llm`` answers and the fake model both return text here. An
    explicit ``direct_vm.mock_llm`` always wins over the fake model.
    """
    from gltest.direct import wasi_mock

    def handle(vm, data):
        prompt = data.get("prompt", "")
        response = vm._match_llm_mock(prompt)
        if response is not None:
            return {"ok": response}
        return {"ok": model.respond(prompt)}

    monkeypatch.setattr(wasi_mock, "_handle_llm_request", handle)
    yield
