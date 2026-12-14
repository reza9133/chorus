"""The live runner must ride out a gateway hiccup while it waits for a receipt.

A live run on Studionet lost two receipts (a reveal and a withdrawal) to a single
"502 Bad gateway" HTML page returned by the RPC gateway while genlayer-py was polling. Both
transactions had succeeded, but the runner gave up at the first bad poll and reported
SUBMISSION_ERROR. These tests drive ``GenLayerChain.write`` with a scripted client (no network,
no genlayer-py needed) and pin the rules:

* a transient failure while waiting only resumes polling the same transaction hash;
* a transaction that was submitted is never sent twice;
* a failure that does not go away, or is not transient, is reported as a receipt problem of a
  transaction that was sent (``RECEIPT_ERROR``), never as a submission problem;
* an expected revert whose receipt cannot be read is never counted as a clean rejection.
"""

import pytest

import scripts.live_e2e as live

GATEWAY_502 = (
    "eth_getTransactionByHash returned invalid JSON: Expecting value: line 1 column 1 (char 0). "
    "Response content: <!DOCTYPE html>\n<!--[if lt IE 7]> <html class=\"no-js ie6 oldie\">\n"
    "<head><title>genlayer.com | 502: Bad gateway</title>"
)
TX_HASH = "0x" + "ab" * 32


def receipt(outcome="SUCCESS"):
    return {"status_name": "FINALIZED", "result_name": "MAJORITY_AGREE",
            "consensus_data": {"leader_receipt": [{"execution_result": outcome}]}}


class FakeClock:
    """Time that only moves when the runner sleeps, so a 502 storm takes no real time."""

    def __init__(self):
        self.now = 1000.0
        self.pauses = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.pauses.append(seconds)
        self.now += seconds


class FakeClient:
    def __init__(self, script):
        self.script = list(script)          # items are receipts or exceptions; the last repeats
        self.sent = 0
        self.polls = 0

    def estimate_transaction_fees_for_write(self, **kwargs):
        return {"fees": "estimated"}

    def estimate_transaction_fees(self):
        return {"fees": "generic"}

    def write_contract(self, **kwargs):
        self.sent += 1
        return TX_HASH

    def wait_for_transaction_receipt(self, **kwargs):
        self.polls += 1
        step = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        if isinstance(step, Exception):
            raise step
        return step


class Account:
    address = "0x" + "11" * 20


def chain_with(monkeypatch, script, wait_seconds=600):
    clock = FakeClock()
    monkeypatch.setattr(live, "time", clock)
    monkeypatch.setattr(live, "STATE_DIR", live.Path("/nonexistent-chorus-state"))  # no dumps
    chain = object.__new__(live.GenLayerChain)
    chain.client = FakeClient(script)
    chain.contract = "0x" + "22" * 20
    chain.accounts = {"alpha": Account()}
    chain.wait_seconds = wait_seconds
    chain._last_rpc = 0.0
    return chain, clock


def test_a_bad_gateway_while_waiting_resumes_the_same_transaction(monkeypatch):
    chain, clock = chain_with(monkeypatch, [Exception(GATEWAY_502), Exception(GATEWAY_502),
                                            receipt()])
    record = chain.write("alpha", "reveal_answer", [])
    assert record.result == "FINISHED_WITH_RETURN" and record.succeeded is True
    assert record.tx_hash == TX_HASH
    assert chain.client.sent == 1                         # never sent again
    assert chain.client.polls == 3                        # the same hash was polled again
    waits = [p for p in clock.pauses if p >= 5]
    assert waits[:2] == [5, 10]                           # pauses grow, they do not hammer the gateway


def test_a_gateway_that_never_recovers_is_a_receipt_error_of_a_sent_transaction(monkeypatch):
    chain, clock = chain_with(monkeypatch, [Exception(GATEWAY_502)], wait_seconds=60)
    record = chain.write("alpha", "withdraw_credit", [])
    assert chain.client.sent == 1
    assert record.tx_hash == TX_HASH
    assert record.result == "RECEIPT_ERROR" and record.succeeded is False   # flagged, not skipped
    assert record.note.startswith("submitted, receipt could not be read")
    assert "<!DOCTYPE" not in record.note and "<html" not in record.note   # no HTML page dumped
    assert clock.now - 1000.0 < 60 + live.MAX_WAIT_PAUSE_SECONDS             # and it stops


def test_an_error_that_is_not_transient_is_not_retried(monkeypatch):
    chain, clock = chain_with(monkeypatch, [ValueError("receipt shape changed")])
    record = chain.write("alpha", "reveal_answer", [])
    assert chain.client.polls == 1 and chain.client.sent == 1
    assert record.result == "RECEIPT_ERROR" and "receipt shape changed" in record.note


def test_a_call_that_never_reached_the_chain_is_still_a_submission_error(monkeypatch):
    chain, clock = chain_with(monkeypatch, [receipt()])

    def refuse(**kwargs):
        raise ValueError("insufficient funds")

    chain.client.write_contract = refuse
    record = chain.write("alpha", "reveal_answer", [])
    assert record.tx_hash == "" and record.result == "SUBMISSION_ERROR"
    assert chain.client.polls == 0


def test_an_expected_revert_with_an_unreadable_receipt_is_not_a_clean_rejection(monkeypatch):
    chain, clock = chain_with(monkeypatch, [Exception(GATEWAY_502)], wait_seconds=30)
    record = chain.write("alpha", "reveal_answer", [], expect="revert")
    assert record.result == "" and record.succeeded is None      # the check cannot pass on this


def test_an_expected_revert_is_read_normally_after_a_hiccup(monkeypatch):
    chain, clock = chain_with(monkeypatch, [Exception(GATEWAY_502), receipt("ERROR")])
    record = chain.write("alpha", "reveal_answer", [], expect="revert")
    assert record.result == "FINISHED_WITH_ERROR" and record.succeeded is False
    assert chain.client.sent == 1


def test_error_text_is_one_short_line_without_a_gateway_page():
    text = live._short(Exception(GATEWAY_502))
    assert "\n" not in text and "<" not in text and "invalid JSON" in text
    assert len(live._short("x" * 1000)) <= 303


def test_the_scenario_runs_only_against_a_contract_with_the_deterministic_ruling():
    assert "deterministic_ruling" in live.REQUIRED_FEATURES
