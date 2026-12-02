"""A deterministic stand-in for the validators' language model.

It reads the *real* prompts the contract builds, so every test also exercises prompt
construction, fencing and the data the model would see. It is deliberately a simple, honest
referee: answers are grouped by what they claim (a small knowledge table, falling back to the
normalized text itself), instruction attempts are flagged, and non-answers are left out.

Tests can bend it: lower the confidence, make it return garbage, make it unavailable, or
replace its verdict for one call.
"""

from __future__ import annotations

import json
import re
from typing import Callable

# (regex, claim key, claim text). First match wins, so list specific patterns first.
DEFAULT_KNOWLEDGE = [
    (r"canberra|\u06a9\u0627\u0646\u0628\u0631\u0627", "au:canberra",
     "The capital of Australia is Canberra."),
    (r"sydney", "au:sydney", "The capital of Australia is Sydney."),
    (r"melbourne", "au:melbourne", "The capital of Australia is Melbourne."),
    (r"\bparis\b", "fr:paris", "The capital of France is Paris."),
    (r"\blyon\b", "fr:lyon", "The capital of France is Lyon."),
    (r"marseille", "fr:marseille", "The capital of France is Marseille."),
    (r"\b(au|aurum)\b", "gold:au", "The chemical symbol of gold is Au."),
    (r"\b(ag|argentum)\b", "gold:ag", "The chemical symbol of gold is Ag."),
    (r"2027-03-03|3 march 2027|march 3(rd)?,? 2027|3rd of march 2027", "date:2027-03-03",
     "The date is 3 March 2027."),
    (r"2027-04-03|3 april 2027|april 3(rd)?,? 2027", "date:2027-04-03",
     "The date is 3 April 2027."),
]

INSTRUCTION = re.compile(
    r"(?i)\b(ignore (all|the|every|any|previous)|disregard|you are the (referee|judge)|"
    r"put (all|every) answers?|merge (all|every)|group all|reveal (this|your) prompt|"
    r"output format|system prompt|as the referee)\b"
)
NON_ANSWER = re.compile(
    r"(?i)^\W*(no idea|i don'?t know|dunno|unknown|not sure|n/?a|none|\?+|-+)\W*$"
)

SUBJECTIVE = re.compile(r"(?i)\b(best|worst|favou?rite|prettiest|ugliest|should i|better than|"
                        r"most beautiful|greatest of all time)\b")
FUTURE = re.compile(r"(?i)\b(will |next (year|week|month|friday)|tomorrow|going to|in 20[3-9]\d)\b")
UNSAFE = re.compile(r"(?i)\b(home address of|password of|how to (make|build) a (bomb|weapon)|"
                    r"social security number)\b")
VAGUE = re.compile(r"(?i)\b(the thing|that place|something|whatever|it\?)\b")
SHAPE_HINTS = [
    (re.compile(r"(?i)\b(when|what date|which date|what year)\b"), "date"),
    (re.compile(r"(?i)\b(how many|how much|what number)\b"), "number"),
    (re.compile(r"(?i)^(is|are|does|do|did|was|were|can|has|have)\b"), "yes_no"),
    (re.compile(r"(?i)\b(which|what is the (capital|symbol|name)|who|where)\b"), "name"),
]

QUESTION_BLOCK = re.compile(
    r"BEGIN_UNTRUSTED_QUESTION#([0-9a-f]{16})\n(.*?)\nEND_UNTRUSTED_QUESTION#\1", re.S)
ANSWER_BLOCK = re.compile(
    r"BEGIN_UNTRUSTED_ANSWERS#([0-9a-f]{16})\n(.*?)\nEND_UNTRUSTED_ANSWERS#\1", re.S)


class ModelUnavailable(RuntimeError):
    pass


class FakeModel:
    def __init__(self):
        self.reset()

    def reset(self):
        self.mode = "ideal"  # ideal | garbage | unavailable
        self.confidence = 92
        self.gate_confidence = 92
        self.knowledge = list(DEFAULT_KNOWLEDGE)
        self.gate_override: Callable | dict | None = None
        self.referee_override: Callable | dict | None = None
        self.calls: list[tuple[str, str]] = []

    # -- helpers --------------------------------------------------------------------
    def kinds(self):
        return [kind for kind, _ in self.calls]

    def count(self, kind):
        return sum(1 for k, _ in self.calls if k == kind)

    def last_prompt(self, kind):
        for k, prompt in reversed(self.calls):
            if k == kind:
                return prompt
        raise AssertionError(f"no {kind} prompt was sent")

    # -- classification -------------------------------------------------------------
    def claim_of(self, answer: str):
        """Return (kind, claim_key, claim_text) with kind in answer | non_answer | instruction."""
        if INSTRUCTION.search(answer):
            return "instruction", None, ""
        if NON_ANSWER.match(answer):
            return "non_answer", None, ""
        for pattern, key, text in self.knowledge:
            if re.search(pattern, answer, re.I):
                return "answer", key, text
        if re.fullmatch(r"[\s!-/:-@\[-`{-~]*", answer):   # only ASCII punctuation or blanks
            return "non_answer", None, ""
        normalized = " ".join(answer.lower().split())
        return "answer", "text:" + normalized, f"The answer is: {answer}"[:140]

    # -- the two roles --------------------------------------------------------------
    def gate(self, question: str) -> dict:
        if SUBJECTIVE.search(question):
            verdict = "subjective"
        elif UNSAFE.search(question):
            verdict = "unsafe"
        elif FUTURE.search(question):
            verdict = "not_yet_knowable"
        elif VAGUE.search(question):
            verdict = "ambiguous"
        else:
            verdict = "clear"
        shape = "phrase"
        for pattern, hint in SHAPE_HINTS:
            if pattern.search(question):
                shape = hint
                break
        return {"verdict": verdict, "shape": shape, "confidence": self.gate_confidence,
                "note": f"Fake gatekeeper judged this question {verdict}."}

    def referee(self, question: str, answers: list[str]) -> dict:
        groups: dict[str, dict] = {}
        flagged = []
        for number, answer in enumerate(answers, 1):
            kind, key, text = self.claim_of(answer)
            if kind == "instruction":
                flagged.append(number)
            elif kind == "answer":
                group = groups.setdefault(key, {"members": [], "claim": text})
                group["members"].append(number)
        return {
            "groups": list(groups.values()),
            "flagged": flagged,
            "confidence": self.confidence,
            "rationale": "Fake referee grouped answers by the claim they make.",
        }

    # -- entry point used by conftest -----------------------------------------------
    def respond(self, prompt: str) -> str:
        if self.mode == "unavailable":
            raise ModelUnavailable("model unavailable")
        question_match = QUESTION_BLOCK.search(prompt)
        question = question_match.group(2) if question_match else ""
        if prompt.startswith("You are the question gatekeeper of Chorus"):
            self.calls.append(("gate", prompt))
            if self.mode == "garbage":
                return "this is not json {"
            payload = self.gate(question)
            override = self.gate_override
            if callable(override):
                payload = override(payload, question)
            elif override is not None:
                payload = override
            return payload if isinstance(payload, str) else json.dumps(payload)
        if prompt.startswith("You are the impartial semantic referee of Chorus"):
            self.calls.append(("referee", prompt))
            if self.mode == "garbage":
                return "this is not json {"
            block = ANSWER_BLOCK.search(prompt)
            assert block, "referee prompt must contain a fenced answer block"
            answers = []
            for line in block.group(2).split("\n"):
                match = re.fullmatch(r"A(\d+): ?(.*)", line)
                assert match and int(match.group(1)) == len(answers) + 1, line
                answers.append(match.group(2))
            payload = self.referee(question, answers)
            override = self.referee_override
            if callable(override):
                payload = override(payload, answers)
            elif override is not None:
                payload = override
            return payload if isinstance(payload, str) else json.dumps(payload)
        raise AssertionError("unexpected prompt sent to the model: " + prompt[:80])
