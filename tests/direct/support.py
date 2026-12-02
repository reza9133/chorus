"""Shared scenario helpers for the Chorus Direct Mode tests."""

import hashlib
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.chorus_tools import commitment as client_commitment  # noqa: E402

CONTRACT = "contracts/chorus.py"
RUNNER = "v0.6.0-rc16"
NOW = "2026-10-01T12:00:00Z"
NOW_TS = int(datetime(2026, 10, 1, 12, 0, tzinfo=timezone.utc).timestamp())
HOUR = 3600
DAY = 24 * HOUR

REWARD = 3 * 10**15
STAKE = 3 * 10**14
MIN_REWARD = 10**14
MIN_STAKE = 10**14
COMMIT_BY = NOW_TS + HOUR
REVEAL_BY = COMMIT_BY + HOUR
ADJUDICATE_BY = REVEAL_BY + 3 * DAY
QUESTION_ID = "Q-001"
QUESTION = "What is the capital city of Australia?"


def at(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat().replace("+00:00", "Z")


def addr(value):
    return "0x" + value.hex().lower().removeprefix("0x")


@dataclass
class Reporter:
    """One reporter's sealed answer."""

    name: str
    who: bytes
    answer: str
    salt: str = ""

    def __post_init__(self):
        if not self.salt:
            self.salt = hashlib.sha256(f"salt-{self.name}".encode()).hexdigest()[:40]

    def seal(self, asker, question_id=QUESTION_ID, answer=None, salt=None):
        return client_commitment(
            addr(asker), question_id, addr(self.who),
            self.answer if answer is None else answer,
            self.salt if salt is None else salt,
        )


def deploy(direct_vm, direct_deploy):
    direct_vm.warp(NOW)
    return direct_deploy(CONTRACT, sdk_version=RUNNER)


def _contract_key(direct_vm):
    address = direct_vm._contract_address
    return bytes(address) if hasattr(address, "__bytes__") else address


def deposit(contract, direct_vm, who, amount):
    """Deposit through the real payable method.

    Direct Mode does not move attached value into the contract's balance, so the deposit is
    mirrored there by hand; that keeps ``get_accounting()['solvent']`` meaningful in tests.
    """
    direct_vm.sender = who
    direct_vm.value = amount
    assert contract.deposit_credit() == amount
    direct_vm.value = 0
    key = _contract_key(direct_vm)
    direct_vm.deal(key, direct_vm._balances.get(key, 0) + amount)


def open_question(contract, direct_vm, asker, question_id=QUESTION_ID, *, text=QUESTION,
                  reward=REWARD, stake=STAKE, low=3, high=8, commit_by=COMMIT_BY,
                  reveal_by=REVEAL_BY, fund=True):
    if fund:
        deposit(contract, direct_vm, asker, reward)
    direct_vm.sender = asker
    return contract.open_question(question_id, text, reward, stake, low, high, commit_by,
                                  reveal_by)


def commit(contract, direct_vm, asker, reporter, question_id=QUESTION_ID, stake=STAKE,
           topup=True):
    if topup:
        deposit(contract, direct_vm, reporter.who, stake)
    direct_vm.sender = reporter.who
    return contract.commit_answer(addr(asker), question_id, reporter.seal(asker, question_id))


def reveal(contract, direct_vm, asker, reporter, question_id=QUESTION_ID, **overrides):
    direct_vm.sender = reporter.who
    contract.reveal_answer(
        addr(asker), question_id,
        overrides.get("answer", reporter.answer),
        overrides.get("salt", reporter.salt),
    )


def adjudicate(contract, direct_vm, asker, caller=None, question_id=QUESTION_ID):
    direct_vm.sender = caller if caller is not None else asker
    contract.adjudicate_question(addr(asker), question_id)


def close(contract, direct_vm, caller, asker, question_id=QUESTION_ID):
    direct_vm.sender = caller
    contract.close_question(addr(asker), question_id)


def credit(contract, who):
    return contract.get_available_credit(addr(who))


def question_of(contract, asker, question_id=QUESTION_ID):
    return contract.get_question(addr(asker), question_id)


def report_of(contract, asker, reporter, question_id=QUESTION_ID):
    return contract.get_report(addr(asker), question_id, addr(reporter.who))


def run_to_adjudication(contract, direct_vm, asker, reporters, question_id=QUESTION_ID,
                        reveal_all=True, **question_kwargs):
    """Open, commit and reveal every reporter, then stand at the start of adjudication."""
    open_question(contract, direct_vm, asker, question_id, **question_kwargs)
    direct_vm.warp(at(NOW_TS + 60))
    for reporter in reporters:
        commit(contract, direct_vm, asker, reporter, question_id,
               stake=question_kwargs.get("stake", STAKE))
    direct_vm.warp(at(COMMIT_BY))
    if reveal_all:
        for reporter in reporters:
            reveal(contract, direct_vm, asker, reporter, question_id)
    direct_vm.warp(at(question_kwargs.get("reveal_by", REVEAL_BY)))


def check_books(contract, addresses, questions=()):
    """Assert the whole ledger is internally consistent.

    addresses: every account that may hold credit or a stake.
    questions: (asker, question_id) pairs whose escrow may still be locked.
    """
    accounting = contract.get_accounting()
    held = sum(credit(contract, who) for who in addresses)
    assert held == accounting["total_credits"], "per-account credits must sum to the aggregate"
    rewards = 0
    stakes = 0
    for asker, question_id in questions:
        question = question_of(contract, asker, question_id)
        if question["status"] == "open":
            rewards += question["reward_wei"]
        for reporter in contract.get_reporters(addr(asker), question_id)["reporters"]:
            stakes += contract.get_report(addr(asker), question_id, reporter)["stake_wei"]
    assert rewards == accounting["total_locked_rewards"], "locked rewards must match open questions"
    assert stakes == accounting["total_locked_stakes"], "locked stakes must match unsettled reports"
    assert accounting["accounted_liabilities"] == (
        accounting["total_credits"] + accounting["total_locked_rewards"]
        + accounting["total_locked_stakes"]
    )
    assert accounting["solvent"], "the contract must stay solvent"
    return accounting
