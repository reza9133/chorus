"""The client helpers must reproduce the contract byte for byte."""

import random
import sys

import pytest

from scripts import chorus_tools as tools

from .support import *  # noqa: F401,F403


def _module(contract):
    return sys.modules[type(contract._instance).__module__]


SAMPLES = ["Canberra", "  spaced \t out\n", "\u06a9\u0627\u0646\u0628\u0631\u0627", "emoji \U0001F600",
           "nul\x00inside", "line\u2028sep", "x" * 240, "a", "Can\u200bberra"]


def test_commitment_parity(direct_vm, direct_deploy, actors):
    chorus = _module(deploy(direct_vm, direct_deploy))
    asker, who = addr(actors[0]), addr(actors[1])
    for sample in SAMPLES:
        for qid in ("Q-001", "a.b_c-d"):
            salt = tools.new_salt()
            clean = chorus._clean(sample)
            assert tools.normalize_answer(sample) == clean
            assert tools.commitment(asker, qid, who, sample, salt) == chorus._commitment(
                tools.question_key(asker, qid), who, clean, salt)


def test_commitment_binds_every_field(direct_vm, direct_deploy, actors):
    base = dict(asker_address=addr(actors[0]), question_id="Q", reporter_address=addr(actors[1]),
                answer="a", salt="s" * 20)
    reference = tools.commitment(**base)
    for field, other in [("asker_address", addr(actors[2])), ("question_id", "R"),
                         ("reporter_address", addr(actors[2])), ("answer", "b"),
                         ("salt", "t" * 20)]:
        assert tools.commitment(**{**base, field: other}) != reference
    # shifting a boundary between fields must not collide thanks to the length prefixes
    assert tools.commitment(**{**base, "question_id": "Qa", "answer": ""[:0] or "x"}) != \
        tools.commitment(**{**base, "question_id": "Q", "answer": "ax"})


def test_client_rejects_what_the_contract_would_reject():
    with pytest.raises(ValueError):
        tools.commitment("0x1", "Q", "0x2", "a", "short")
    with pytest.raises(ValueError):
        tools.commitment("0x1", "Q", "0x2", "   ", "s" * 20)
    with pytest.raises(ValueError):
        tools.commitment("0x1", "Q", "0x2", "x" * 241, "s" * 20)
    assert len(tools.new_salt()) == 43 and tools.SALT_PATTERN.fullmatch(tools.new_salt())


def test_quote_fence_and_block_parity(direct_vm, direct_deploy):
    chorus = _module(deploy(direct_vm, direct_deploy))
    rng = random.Random(7)
    alphabet = list("abc XYZ\u200b\u202e\u2060\ufeff\x07\n\t#:_-") + [
        "BEGIN_UNTRUSTED_", "end_untrusted_", "\u06a9", "\U0001F600"]
    for _ in range(200):
        text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 40)))
        assert tools.quote(text) == chorus._quote(text)
        answers = [chorus._clean(text), "Canberra"]
        assert tools.answer_block(answers) == chorus._answer_block(answers)
        assert tools.referee_fence_tag(text, answers) == chorus._fence_tag(
            "referee", chorus._quote(text), chorus._answer_block(answers))
        assert tools.gate_fence_tag(text) == chorus._fence_tag("gate", chorus._quote(text))
