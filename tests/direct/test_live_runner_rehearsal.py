"""Rehearse scripts/live_e2e.py offline, against the real contract in Direct Mode.

The live run on Studionet takes over an hour of real waiting, so every line of the runner that
does not depend on the network is exercised here first: the same Scenario, the same fixtures,
the same checks and the same report writer, driven through a simulated chain whose
transactions take 60 simulated seconds each (so the deadline margins are realistic). The model
is the deterministic fake; the contract is the unmodified contracts/chorus.py.
"""

import json

import pytest

import scripts.live_e2e as live
from tests.direct.support import CONTRACT, NOW_TS, RUNNER, at

TX_SECONDS = 60
SIMULATED_NET_FEE = 2 * 10**12   # what a withdrawing caller pays on Consensus v0.6, net of refund
NAMES = live.ACCOUNTS


class DirectChain(live.Chain):
    """A Chain backed by the Direct Mode VM instead of a network."""

    def __init__(self, direct_vm, contract, actors, info_override=None):
        self.vm = direct_vm
        self.contract = contract
        self.raw = dict(zip(NAMES, actors))
        self.clock = NOW_TS
        self.balances = {name: 0 for name in NAMES}
        self.info_override = info_override
        self.sent = []
        self.vm.warp(at(self.clock))

    def now(self):
        return self.clock

    def sleep_until(self, timestamp, reason):
        self.clock = max(self.clock, int(timestamp))
        self.vm.warp(at(self.clock))

    def address(self, name):
        return "0x" + self.raw[name].hex()

    def balance(self, name_or_address):
        return self.balances[name_or_address]

    def fund(self, name, wei):
        self.balances[name] += wei
        return True

    def read(self, function, args):
        if function == "get_info" and self.info_override is not None:
            return self.info_override
        return getattr(self.contract, function)(*args)

    def write(self, name, function, args, value=0, label="", expect="success"):
        record = live.TxRecord(label or function, self.address(name), function, expected=expect)
        self.clock += TX_SECONDS
        self.vm.warp(at(self.clock))
        self.vm.sender = self.raw[name]
        self.vm.value = value
        self.sent.append((name, function))
        credit_before = 0
        if function == "withdraw_credit":
            credit_before = int(self.contract.get_available_credit(self.address(name)))
        succeeded, reason = False, ""
        try:
            getattr(self.contract, function)(*args)
            succeeded = True
        except Exception as error:  # a contract revert, as the network would report it
            reason = getattr(error, "message", None) or str(error)
        finally:
            self.vm.value = 0
        if succeeded:
            # Direct Mode does not move native value by itself, so mirror it here.
            held = self.vm._balances.get(self.vm._contract_address, 0)
            if function == "deposit_credit":
                self.balances[name] -= value
                self.vm.deal(self.vm._contract_address, held + value)
            elif function == "withdraw_credit":
                self.balances[name] += credit_before - SIMULATED_NET_FEE
                self.vm.deal(self.vm._contract_address, held - credit_before)
        record.tx_hash = "0x" + format(len(args) * 7919 + self.clock, "064x")
        record.status = "FINALIZED"
        record.result = "FINISHED_WITH_RETURN" if succeeded else "FINISHED_WITH_ERROR"
        record.note = "simulated" + (f"; reason={reason}" if reason else "")
        record.seconds = float(TX_SECONDS)
        return record


def _state():
    return {"run_id": "sim", "question_au": "LIVE-SIM-AU", "question_fr": "LIVE-SIM-FR",
            "keys": {}, "done": {}, "salts": {name: live.new_salt() for name in live.REPORTERS}}


@pytest.fixture
def rehearsal(direct_vm, direct_deploy, actors, tmp_path, monkeypatch):
    direct_vm.warp(at(NOW_TS))
    contract = direct_deploy(CONTRACT, sdk_version=RUNNER)
    monkeypatch.setattr(live, "REPORT_DIR", tmp_path / "reports")
    monkeypatch.setattr(live, "STATE_DIR", tmp_path / ".live")
    monkeypatch.setattr(live, "BALANCE_SETTLE_SECONDS", 0)   # the simulated balance never lags
    monkeypatch.setattr(live.time, "sleep", lambda seconds: None)
    return DirectChain(direct_vm, contract, actors), tmp_path


def _failed(report):
    return [f"{c.section}: {c.name} (expected {c.expected}, saw {c.observed})"
            for c in report.checks if not c.passed]


def test_the_whole_live_scenario_passes_against_the_real_contract(rehearsal):
    chain, _ = rehearsal
    report = live.Report()
    scenario = live.Scenario(chain, report, _state(), 3000, 1500, None)
    scenario.run()
    assert not _failed(report), "\n".join(_failed(report))
    names = {c.name for c in report.checks}
    for expected in (
        "validators reject a subjective question: rejected",
        "validators reject a not_yet_knowable question: reverted for the intended reason",
        "foxtrot's instruction to the referee is flagged and excluded",
        "charlie's answer joined the winning group",
        "France reaches no ruling",
        "get_ruling serves the resolved Australia ruling",
        "alpha's record changed as expected",
        "alpha withdraw_credit succeeded",
    ):
        assert expected in names, expected
    assert len(report.checks) >= 100
    fee_checks = [c for c in report.checks if "net of the transaction fee" in c.name]
    # asker (refunded reward), alpha, bravo, charlie, delta (winnings) and hotel (refund)
    assert len(fee_checks) == 6 and all(c.passed for c in fee_checks)
    # every "intended reason" check really saw the contract's error text in this rehearsal
    reasons = [c for c in report.checks if "reverted for the intended reason" in c.name]
    assert reasons and all("error text not exposed" not in str(c.observed) for c in reasons)
    # realistic transaction times still fit inside the default windows with a safety margin
    assert chain.now() - NOW_TS < 3 * 3600


def test_main_writes_a_report_and_exits_zero(rehearsal):
    chain, tmp_path = rehearsal
    code = live.main([], chain_factory=lambda state: chain)
    assert code == 0
    reports = sorted((tmp_path / "reports").glob("live-e2e-*.md"))
    assert len(reports) == 1
    text = reports[0].read_text()
    assert text.startswith("# Chorus live end-to-end report - PASS")
    assert "contract_version: `1.0.0`" in text
    assert "## Adjudication of `LIVE-" in text and "majority_ruling" in text
    payload = json.loads(next((tmp_path / "reports").glob("live-e2e-*.json")).read_text())
    assert payload["failed"] == 0 and payload["passed"] >= 100


def test_check_only_stops_before_any_transaction(rehearsal):
    chain, _ = rehearsal
    code = live.main(["--check-only"], chain_factory=lambda state: chain)
    assert code == 0
    assert chain.sent == []


def test_a_wrong_contract_fails_the_preflight(rehearsal):
    chain, _ = rehearsal
    other = DirectChain(chain.vm, chain.contract, list(chain.raw.values()),
                        info_override={"name": "Sieve", "version": "0.4.0", "features": []})
    code = live.main(["--check-only"], chain_factory=lambda state: other)
    assert code == 1


def test_the_runner_notices_a_broken_adjudication(rehearsal, model):
    """If the model ever stops flagging instructions, the live checks must say so."""
    chain, _ = rehearsal
    model.referee_override = lambda payload, answers: {**payload, "flagged": []}
    report = live.Report()
    live.Scenario(chain, report, _state(), 3000, 1500, None).run()
    failed = " | ".join(_failed(report))
    assert "foxtrot" in failed and not report.all_passed


def test_interrupted_runs_resume_without_repeating_transactions(rehearsal):
    chain, _ = rehearsal
    state = _state()
    first = live.Scenario(chain, live.Report(), state, 3000, 1500, None)
    first.phase_funding()
    first.phase_gate()
    sent = len(chain.sent)
    second = live.Scenario(chain, live.Report(), state, 3000, 1500, None)
    second.phase_gate()   # everything is already done
    assert len(chain.sent) == sent
