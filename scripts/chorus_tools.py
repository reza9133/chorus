"""Client-side helpers for Chorus reporters and operators.

Computing a commitment locally is the only safe way to do it: sending the answer and salt to
any remote service (including an RPC node) before the reveal window would leak the sealed
answer.

Everything here mirrors the contract byte for byte; tests/direct/test_client_parity.py fails
if the two ever drift apart.
"""

from __future__ import annotations

import hashlib
import re
import secrets

COMMITMENT_DOMAIN = "chorus-answer-v1"
FENCE_DOMAIN = "chorus-fence-v1"
SALT_PATTERN = re.compile(r"[A-Za-z0-9_.~-]{16,64}")
MAX_ANSWER = 240

_INVISIBLE = re.compile(
    "[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180e\u200b-\u200f"
    "\u202a-\u202e\u2060-\u206f\u3164\ufe00-\ufe0f\ufeff\uffa0\ufff9-\ufffb]"
)
_CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")


def normalize_answer(text: str) -> str:
    """The exact string the contract seals and stores: whitespace collapsed, NULs removed.

    Commit to the *normalized* answer and reveal the same string. The contract normalizes
    whatever it receives, so a reveal with stray whitespace still matches, but normalizing
    before you hash is what makes the commitments equal.
    """
    return " ".join(str(text).replace("\x00", " ").split())


def sha256_hex(raw: bytes) -> str:
    """0x-prefixed lowercase SHA-256."""
    return "0x" + hashlib.sha256(raw).hexdigest()


def new_salt() -> str:
    """A fresh 43-character URL-safe salt with 256 bits of entropy."""
    return secrets.token_urlsafe(32)


def question_key(asker_address: str, question_id: str) -> str:
    return asker_address.lower() + ":" + question_id


def commitment(asker_address: str, question_id: str, reporter_address: str, answer: str,
               salt: str) -> str:
    """Return the sealed-answer commitment exactly as the contract recomputes it."""
    if not SALT_PATTERN.fullmatch(salt):
        raise ValueError("salt must be 16-64 characters from [A-Za-z0-9_.~-]")
    normalized = normalize_answer(answer)
    if not normalized or len(normalized) > MAX_ANSWER:
        raise ValueError(f"answer must be 1-{MAX_ANSWER} characters after normalization")
    fields = [
        COMMITMENT_DOMAIN,
        question_key(asker_address, question_id),
        reporter_address.lower(),
        normalized,
        salt,
    ]
    data = b""
    for field in fields:
        encoded = field.encode("utf-8")
        data += len(encoded).to_bytes(4, "big") + encoded
    return "0x" + hashlib.sha256(data).hexdigest()


def quote(text: str) -> str:
    """Mirror of the contract's ``_quote``: what a document looks like inside a prompt."""
    cleaned = _CONTROL.sub(" ", _INVISIBLE.sub("", text))
    return re.sub(r"(?i)(begin|end)_untrusted_", r"\1-untrusted-", cleaned)


def fence_tag(kind: str, *parts: str) -> str:
    """Mirror of the contract's ``_fence_tag`` (SHA-256 of the fenced text itself)."""
    data = "\x1f".join((FENCE_DOMAIN, kind) + tuple(parts)).encode("utf-8")
    return hashlib.sha256(data).hexdigest()[:16]


def answer_block(answers: list[str]) -> str:
    return "\n".join(f"A{position}: {quote(answer)}" for position, answer in enumerate(answers, 1))


def referee_fence_tag(question: str, answers: list[str]) -> str:
    """The tag the referee prompt of this question and answer list will carry."""
    return fence_tag("referee", quote(question), answer_block(answers))


def gate_fence_tag(question: str) -> str:
    return fence_tag("gate", quote(question))
