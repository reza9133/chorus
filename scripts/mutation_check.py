#!/usr/bin/env python3
"""Mutation check: inject deliberate bugs into a COPY of the project and confirm the tests fail.

A passing test suite only proves something if it would fail when the contract is wrong. This
script copies the project to a temporary directory, applies one bug at a time to the copy of
contracts/chorus.py, runs the Direct Mode suite and reports whether the bug was caught
("killed") or went unnoticed ("SURVIVED"). The real contract is never modified.

    python scripts/mutation_check.py            # all mutants (about 10 minutes)
    python scripts/mutation_check.py --quick    # first 4 mutants only

Exit status is 0 only if every mutant was killed.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# (name, exact original text, replacement). Each original must occur exactly once.
MUTATIONS = [
    ("majority uses >= instead of >",
     'len(groups[0]["members"]) * 2 > count', 'len(groups[0]["members"]) * 2 >= count'),
    ("remainder goes to the last winner",
     'extra = share + (remainder if position == 0 else 0)',
     'extra = share + (remainder if position == len(recipients) - 1 else 0)'),
    ("no reward refund when undecided",
     '            credited += reward\n            self._add_credit(asker_hex, reward)\n',
     '            credited += reward\n'),
    ("reveal skips the commitment check",
     'if expected != report.commitment:', 'if False:'),
    ("flagged answers stay inside groups",
     'members = [member for member in group["members"] if member not in flagged]',
     'members = list(group["members"])'),
    ("anyone may adjudicate",
     'if sender != question.asker and not any(report.reporter == sender for report in revealed):',
     'if False:'),
    ("flagged reporters are refunded when undecided",
     'if report.status == REVEALED and int(report.index) not in flagged',
     'if report.status == REVEALED'),
    ("commitment ignores the reporter address",
     'fields = [COMMITMENT_DOMAIN, question_key, reporter_hex.lower(), answer, salt]',
     'fields = [COMMITMENT_DOMAIN, question_key, "", answer, salt]'),
    ("withdraw_credit does not debit the ledger",
     '        self._spend_credit(owner.as_hex.lower(), amount)\n        _send_gen',
     '        _send_gen'),
    ("commit does not lock the stake",
     '        self._spend_credit(reporter_hex, stake)\n'
     '        self.total_locked_stakes = u256(int(self.total_locked_stakes) + stake)\n'
     '        self.reports[report_key]',
     '        self.total_locked_stakes = u256(int(self.total_locked_stakes) + stake)\n'
     '        self.reports[report_key]'),
    ("winners do not get their stake back", 'payout = stake + extra', 'payout = extra'),
    ("unrevealed stakes are not forfeited",
     'report.outcome = UNREVEALED\n                self._count(reporter_hex, "unrevealed")\n'
     '            forfeited += stake',
     'report.outcome = UNREVEALED\n                self._count(reporter_hex, "unrevealed")\n'
     '            forfeited += 0'),
    ("low confidence is treated as decisive",
     'if analysis["confidence"] < MIN_CONFIDENCE:\n        return INCONCLUSIVE',
     'if False:\n        return INCONCLUSIVE'),
    ("validators do not compare the winners",
     'return _signature(left["analysis"], count) == _signature(right["analysis"], count)',
     'return True'),
    ("no adjudication cooldown", 'if now < int(question.retry_at):', 'if False:'),
    ("reveal window off by one",
     'not int(question.commit_by) <= now < int(question.reveal_by)',
     'not int(question.commit_by) <= now <= int(question.reveal_by)'),
    ("asker may answer their own question", 'if reporter == question.asker:', 'if False:'),
    ("the gate verdict is ignored", 'if outcome != "clear":', 'if False:'),
    ("close allowed while adjudication is possible",
     'raise gl.vm.UserError("[EXPECTED] Adjudication is still possible")',
     'settlement = "forced"'),
    ("flagged answers shrink the majority denominator",
     'if groups and len(groups[0]["members"]) * 2 > count:',
     'if groups and len(groups[0]["members"]) * 2 > count - len(analysis["flagged"]):'),
    # The ruling must follow the validated winners (steward finding: a ruling that contradicts
    # the winners must never be published or approved).
    ("the ruling is taken from a losing group",
     'question.ruling = claims[0]', 'question.ruling = claims[-1]'),
    ("the representative ignores how often a phrasing is repeated",
     'best = min(range(len(texts)), key=lambda position: (-counts[keys[position]], position))',
     'best = 0'),
    ("equally common phrasings go to the latest commit",
     'key=lambda position: (-counts[keys[position]], position))',
     'key=lambda position: (-counts[keys[position]], -position))'),
    ("the published ruling keeps hidden and bidirectional characters",
     'return (_clean(_sanitize(answer)) or _clean(answer))[:MAX_ANSWER]',
     'return _clean(answer)[:MAX_ANSWER]'),
    ("a result may carry fields beside its analysis",
     'if set(value) != {"kind", "outcome", "analysis"}:', 'if False:'),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--quick", action="store_true", help="only the first 4 mutants")
    args = parser.parse_args()

    original = (ROOT / "contracts" / "chorus.py").read_text()
    mutants = MUTATIONS[:4] if args.quick else MUTATIONS
    for name, old, new in mutants:
        if original.count(old) != 1:
            print(f"mutation '{name}' no longer matches the contract exactly once; update it")
            return 2

    survivors = []
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp) / "chorus"
        work.mkdir()
        for item in ("contracts", "scripts", "tests", "pytest.ini", "gltest.config.yaml",
                     "requirements.txt"):
            source = ROOT / item
            if source.is_dir():
                shutil.copytree(source, work / item,
                                ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
            else:
                shutil.copy2(source, work / item)
        env = {**os.environ, "GENVM_VERSION": os.environ.get("GENVM_VERSION", "v0.6.0-rc16")}
        for name, old, new in mutants:
            (work / "contracts" / "chorus.py").write_text(original.replace(old, new))
            run = subprocess.run(
                [sys.executable, "-m", "pytest", "tests/direct", "-x", "-q", "-p",
                 "no:cacheprovider", "--ignore=tests/direct/test_monkey.py"],
                cwd=work, capture_output=True, text=True, env=env)
            caught = run.returncode != 0
            print(("killed   " if caught else "SURVIVED ") + name, flush=True)
            if not caught:
                survivors.append(name)
    print(f"{len(mutants) - len(survivors)}/{len(mutants)} mutants killed")
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())
