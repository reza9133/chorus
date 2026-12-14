# Chorus

**A semantic Schelling-point oracle for open-ended questions, built on GenLayer.**

Ask a question in plain language, lock a reward, and let strangers answer in their own words and in any language. Chorus pays the people whose answers say the same thing, as long as they are a strict majority, and publishes the winners' answer on chain as a ruling that other contracts can read.

The hard part of an oracle like this has always been *deciding which free-text answers mean the same thing*. "Canberra", "The capital of Australia is Canberra." and the same sentence in Persian are one claim; "Canberra, not Sydney" is Canberra too. No deterministic code can do that. GenLayer validators can, so Chorus is built around them: the AI reads meaning, deterministic code moves money.

> **Status.** Deployed on GenLayer Studionet at [`0x01E6bb6991503F67Ee25bBE48917f77E35AFC99f`](https://explorer-studio.genlayer.com/address/0x01E6bb6991503F67Ee25bBE48917f77E35AFC99f) and verified end to end with real validators and a real LLM: the live run passed **140 of 140 checks** ([report](reports/live-e2e-20261214T082854Z.md)). The contract, tests and the runner were also verified offline against the real GenVM v0.4 runner (`v0.6.0-rc16`) with a deterministic stand-in for the validators' model. Real model output is probabilistic, so a failed *semantic* live check on a re-run is a finding to inspect, not automatically a bug; see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). **Live app:** <https://chorus-b3m.pages.dev/> · frontend source in [`frontend/`](frontend/).
>
> **v1.1.0.** The ruling is derived by contract code from the validated winners instead of being a sentence the referee model wrote (see [docs/DESIGN.md](docs/DESIGN.md#why-the-ruling-cannot-contradict-the-winners)). The address, live report and live app above are of v1.1.0: the live run confirmed on the real network that the ruling is a verbatim winning answer and that every winner's group claim equals it.

## Where the AI sits, and what it may never do

Chorus is useless without GenLayer's validators and the validators are harmless without Chorus. The AI has three jobs, and each one is a *bounded classification* whose decisive part must be reproduced by independent validators (the Equivalence Principle). The fourth step, publishing the ruling, is plain contract code with no model text in it:

| AI role | When | What validators must agree on |
| --- | --- | --- |
| **Suitability gate** | inside `open_question`, before any value is locked | the verdict: `clear`, `ambiguous`, `subjective`, `not_yet_knowable` or `unsafe` |
| **Semantic referee** | `adjudicate_question` | the exact membership of the winning group |
| **Injection screen** | same call | the exact set of answers that try to instruct the referee |
| **Ruling** (code, not AI) | after the call | nothing to compare: the contract derives the ruling from the agreed winners (a verbatim winning answer); the model writes no published text |

What the model **cannot** do, by construction:

- it never moves money: payouts are computed by deterministic code from the agreed membership;
- it never judges truth: it only says which answers *claim the same thing*, whether or not the claim is true;
- a flagged answer can never win, and flagging cannot hollow out a majority: the majority is measured against **all** revealed answers;
- it writes no ruling: the published ruling and every published group claim are verbatim answers chosen by contract code from the agreed winners, so a ruling can never contradict the winners the validators approved. A result that carries claim or ruling text of its own is rejected as non-canonical;
- only its rationale and confidence value are stored for transparency; they are never compared and never authorize anything.

## The life of a question

```
 asker                       reporters                         validators (AI)
 -----                       ---------                         ---------------
 deposit_credit
 open_question  ───────────────────────────────────────────►  suitability gate
   (reward escrowed only if the verdict is "clear")
                 commit_answer   sealed sha256, stake locked
                 withdraw_commit (optional, until commit_by)
                 ── commit_by ──
                 reveal_answer   contract recomputes the hash
                 ── reveal_by ──
 adjudicate_question  (asker or a revealed reporter)  ─────►  semantic referee:
                                                               groups of equal claims,
                                                               flagged instruction attempts
        strict majority of ALL revealed answers?
          yes  ─►  RESOLVED   winners split the reward + every forfeited stake
          no   ─►  UNDECIDED  reward returns to the asker, honest reporters are refunded
 close_question  (anyone; no ruling is possible any more)
 withdraw_credit (everyone, only their own credit)
```

## Rules at a glance

- **Majority.** A group wins only with *strictly more than half of all revealed answers*. Exactly half is not a majority. Two groups can never both win.
- **Resolved.** Winners get their stake back plus an equal share of `reward + every forfeited stake`. The integer remainder goes to the earliest winner. Everyone else forfeits: outvoted, non-answers, flagged answers and reporters who never revealed.
- **Undecided** (no majority, too few reveals, adjudication deadline or retry budget spent). Nobody is punished for dissent. The reward returns to the asker; stakes of reporters who never revealed and of flagged reporters are shared by the honest revealed reporters; if there are none, they return to the asker.
- **Pull payments.** Settlement only moves numbers on an internal ledger and emits no transfers, so there is no partial-failure state. Everyone later withdraws only their own credit in one transfer.
- **Windows.** `commit_by` ≥ 2 min after opening, `reveal_by` ≥ 2 min after `commit_by` (at most 7 days), adjudication open for 3 days after `reveal_by`.
- **Adjudication budget.** At most 6 calls and 3 inconclusive assessments per question, with a cooldown that doubles from 60 s. Only the asker or a revealed reporter may call, so a stranger cannot burn the budget.
- **Limits.** 3 to 12 reporters, answers up to 240 characters, questions up to 400.

## Contract API (`contracts/chorus.py`, v1.1.0)

Writes: `deposit_credit` (payable), `withdraw_credit`, `open_question`, `cancel_question`, `commit_answer`, `withdraw_commit`, `reveal_answer`, `adjudicate_question`, `close_question`.

Views: `get_info`, `get_accounting`, `get_available_credit`, `get_question`, `get_report`, `get_reporters`, `get_question_bundle` (question, every report and the tally in one read), `get_ruling` (the oracle read), `get_question_count`, `list_questions` (newest first, max 20 per page), `get_record` (per-address counters and `majority_rate_bps`).

Every error that a caller can cause starts with `[EXPECTED]`.

### Using Chorus as an oracle

```python
ruling = chorus.get_ruling(asker_address, "my-question-id")
if ruling["resolved"]:           # the only flag that means a ruling exists
    answer, support, revealed = ruling["ruling"], ruling["support"], ruling["revealed"]
```

The ruling is a **verbatim winning answer**, not a model-written sentence: the representative of the winning group is its most repeated phrasing (case, punctuation and spacing ignored), ties go to the earliest committed answer, and hidden or bidirectional control characters are removed before it is published. Because the winners are what validators agree on and the ruling is a function of them, the ruling cannot contradict the winners. The same rule gives every group's `claim` in `get_question_bundle` and `get_report`. The answer is written in whatever phrasing or language the winners used, so compare it using the question's answer `shape` (name, number, date, yes_no, phrase) rather than expecting one normalized sentence.

A ruling is "what a strict majority of staked reporters independently said", not a proof of truth. Choose the stake and the reporter cap so that bribing a majority costs more than the answer is worth to the briber.

## Answering a question

The commitment is `sha256` over length-prefixed fields: domain, question key, your address, your answer, your salt. Compute it **locally** with the helper that mirrors the contract byte for byte; never send an answer or salt anywhere before the reveal window.

```python
from scripts.chorus_tools import commitment, new_salt

salt = new_salt()                      # keep it; you need it to reveal
seal = commitment(asker, "my-question-id", my_address, "Canberra", salt)
# deposit_credit(value >= stake), then commit_answer(asker, "my-question-id", seal)
# after commit_by:  reveal_answer(asker, "my-question-id", "Canberra", salt)
```

Whitespace is collapsed before sealing (`normalize_answer`). A reveal that does not match its commitment is refused, and a reporter who never reveals forfeits the stake.

## Project layout

```
contracts/chorus.py           the Intelligent Contract (GenVM v0.4)
artifacts/chorus.abi.json     ABI generated against runner v0.6.0-rc16
scripts/preflight.py          release gate: rules, lint, schema, every test
scripts/live_e2e.py           end-to-end run on Studionet with a written report
scripts/run_live_e2e.sh       Codespaces wrapper: gate, deploy, live run, commit report
scripts/chorus_tools.py       client helpers (commitment, normalization, fence tags)
scripts/mutation_check.py     injects deliberate bugs and checks the tests catch them
scripts/abi_schema.py         ABI generation for v0.4 .zip runners
tests/direct/                 Direct Mode suite (real runner, deterministic fake model)
docs/DESIGN.md                mechanism, equivalence argument and threat model
docs/DEPLOYMENT.md            deploy and live verification on Studionet
frontend/                     multi-page dApp (Vite): EIP-6963 wallets, docs, video demo
```

## Getting started

```bash
python -m pip install -r requirements.txt
python scripts/preflight.py --write-schema      # lint + ABI + every offline test
python scripts/live_e2e.py --deploy             # deploy to Studionet and run the live scenario
```

Studionet runs Studio v0.123 (Consensus v0.6) and GenVM v0.4: every deploy and write needs `fees`, and the contract must carry the v0.4 runner header. Both are handled; see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Frontend

`frontend/` is a complete multi-page web app for this contract on Studionet (`0x01E6bb6991503F67Ee25bBE48917f77E35AFC99f`):
explore and open questions, seal / reveal / adjudicate / withdraw from the browser, a local salt vault, an oracle lookup,
full documentation and a video demo. Wallets are discovered with EIP-6963 with working connect, disconnect and network switch.

```bash
cd frontend && npm install && npm run dev      # or: npm run build  (static site in frontend/dist)
```

Live app: <https://chorus-b3m.pages.dev/>. See [frontend/README.md](frontend/README.md) for configuration, Cloudflare Pages settings and the tests.

## How it was tested

- **294 offline tests in the release gate.**
- **Direct Mode on the real runner** (`genlayer-test==0.30.0`, GenVM runner `v0.6.0-rc16`): unit, scenario, equivalence (`run_validator`), prompt-safety and client-parity tests. Leader and validator closures are pickled exactly as on the network, and a test proves that guard would catch a bad closure.
- **A deterministic fake model** reads the real prompts the contract builds, so prompt construction, fencing and parsing are exercised end to end.
- **Ruling regression suite** (`tests/direct/test_ruling.py`): a referee whose grouping is right but whose written claim contradicts the winners can never change the published ruling; a leader result carrying claim or ruling text is rejected by validators even when its winners and flags are right; the representative answer is checked in isolation and over random questions against an independent implementation of the rule.
- **Randomized reference model**: 40 random schedules compared against an independently coded payout computation, to the wei.
- **Chaos testing**: randomized lifecycles with garbage calls interleaved at every step and a ghost ledger kept outside the contract (12 seeds in the gate; seeds 0-29 were run clean before release, and `CHORUS_CHAOS_SEEDS=60` soaks deeper). The test first measured how much of the state space it reaches, which led to steering it: it now reaches resolved, no-majority, quorum-failure and cancelled questions.
- **Mutation testing** (`scripts/mutation_check.py`, runs on a temporary copy): 25 deliberately injected bugs (majority off by one, remainder to the wrong winner, skipped commitment check, lost refund, ignored cooldown, a ruling taken from a losing group, hidden characters kept in a ruling, and more); all 25 were caught.
- **Live-runner rehearsal**: the whole live scenario, report writer included, runs offline against the real contract through a simulated chain.
- **Live-runner resilience** (`tests/direct/test_live_chain_resilience.py`): a gateway 502 while waiting for a receipt resumes polling the same transaction, never resends it, and an unreadable receipt is reported as `RECEIPT_ERROR`, not `SUBMISSION_ERROR`.

## Known limits

- Chorus reports agreement, not truth. A coalition holding a majority of the revealed answers decides the ruling; a coalition holding half can only block it, at the cost of fees.
- Questions need a focal answer that independent people can look up. The gate screens for that, but it is a filter, not a security boundary: an asker can try to talk it into `clear`, and the only damage is a question that fails to converge, in which case nobody loses a stake.
- Model quality sets the ceiling: if validators' models genuinely disagree about whether two answers say the same thing, the call simply does not reach consensus and is retried within its budget.
- Withdrawals send native GEN to the caller; withdraw to an externally owned account.
