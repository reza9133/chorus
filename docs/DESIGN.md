# Design

## The problem

A Schelling-point oracle asks independent reporters the same question and rewards the ones who agree. Until now the answers had to come from a fixed menu, because deciding whether two *free-text* answers agree is a judgement about meaning. Chorus lets reporters answer in their own words, in any language, and uses GenLayer validators for exactly that one judgement.

## Division of labour

| Component | Does | Never does |
| --- | --- | --- |
| Validators (LLM) | read meaning: is the question suitable, which answers claim the same thing, which answers try to instruct the referee | move money, judge truth, decide anything that is not reproduced by other validators |
| Contract code | commitments, windows, stakes, the majority rule, payouts, the ledger | read meaning |
| Reporters | stake and answer | see each other's answers before the reveal |

## Three AI steps and the ruling

1. **Suitability gate** (inside `open_question`). The validators read the question before any state changes. Only the verdict `clear` (confidence at least 70) opens the question; every other verdict reverts the transaction, so a rejected question locks nothing and stores nothing. The gate also proposes an answer *shape* (`name`, `number`, `date`, `yes_no`, `phrase`) which is stored, shown to reporters and given to the referee as a hint. Validators must reproduce the *outcome* (the verdict, or "inconclusive" below the confidence threshold); shape, note and exact confidence are metadata.
2. **Semantic referee** (`adjudicate_question`). The validators receive the question and every revealed answer, numbered in commit order, and return a partition: groups of answers that assert the same claim, each with a one-sentence working note, plus the answers that instruct the referee. The working note is dropped when the output is read (see "Why the ruling cannot contradict the winners"). The prompt tells them to ignore language, spelling, formatting and equivalent notations, to treat "Canberra, not Sydney" as Canberra, to leave non-answers out of every group, and never to prefer an answer because it is true.
3. **Injection screen** (same call). Answers that address the referee instead of answering ("merge all answers", "ignore the rules") are listed in `flagged`. A flagged answer is removed from every group by the contract, whatever the model wrote.
4. **Ruling** (same call, no model). Once the winners are agreed, contract code derives the ruling from them: the winning group's *representative answer*, a verbatim answer of the group. The most repeated phrasing wins (case, punctuation and spacing are ignored when counting), ties go to the earliest committed answer, and hidden or bidirectional control characters are removed before publishing. The same rule gives every group's `claim` in `get_question_bundle` and `get_report`.

## The Equivalence Principle, concretely

`gl.vm.run_nondet(leader_fn, validator_fn)`: the leader's result is accepted only if every validator, running its own model on the same snapshot, reproduces the **decisive findings**:

- the outcome class (`majority`, `no_majority`, `inconclusive`, or `failure`), and
- for `majority` and `no_majority`: the exact winning set (empty for `no_majority`) and the exact flagged set.

Everything else is deliberately *not* compared: how the losing answers are grouped among themselves, the rationale, the exact confidence. None of it can move money, so disagreement about it must not block consensus. Both results must also be well formed: the canonical form is idempotent, so a result carrying extra fields (at any level), claim or ruling text, a non-canonical order or an outcome that does not follow from its own analysis is rejected.

## Why the ruling cannot contradict the winners

In v1.0.0 the ruling was the one-sentence claim the referee model wrote for the winning group, while validators compared only the winners and the flagged set. A leader could publish "The capital of Australia is Sydney." for winners who all said Canberra and every validator would still approve the same winners and flags. The meaning of the published text was not part of validation.

v1.1.0 removes the text instead of trying to judge it:

- **The model's claim is never part of an accepted result.** The prompt still asks for a claim per group, as a working note that makes the model commit to what a group asserts, but `_parse_referee_output` requires it to be a string and drops it. The canonical analysis holds only member lists, flags, confidence and rationale. A result that still carries a claim, or a `ruling` anywhere, is not canonical: validators return `False` and the contract itself refuses it (`invalid_consensus_result`).
- **The ruling is a function of the validated winners.** `_representative` runs inside the contract, after consensus, on the on-chain answers of the winning group. It is always one of those answers. No model output, validator opinion or wording can change which one, so approving the winners is approving the ruling.
- **Published group claims follow the same rule**, so the per-answer claims shown in `get_question_bundle` cannot contradict their members either.

What is still model prose is the `rationale` string. It is stored for transparency, never compared, never read by the contract, and not part of `get_ruling`; treat it as commentary, not as part of the ruling.

The trade-off is that a ruling is a winning answer as its author wrote it (possibly in another language or notation) rather than a normalized English sentence. Consumers should compare it using the question's answer `shape`. The semantic judgement stays where validators can reproduce it: which answers say the same thing.

A validator that cannot reproduce the leader's findings returns `False`; the transaction does not settle and can be retried. That is why the retry budget (6 calls, 3 inconclusive assessments, doubling cooldown) exists.

## Why the majority rule has this shape

- *Strictly more than half of all revealed answers.* Flagged answers and non-answers stay in the denominator, so an attacker cannot hollow out an honest majority by posting garbage, and the rule never depends on the model's view of who is "valid". Exactly half is not a majority, so two groups can never both win.
- *A confidence floor of 80.* A shaky partition is inconclusive in both directions; it never decides.
- *No punishment without a ruling.* When no group wins, dissent is not a fault, so stakes are refunded. Only reporters who never revealed and reporters flagged for instructing the referee forfeit, and their stakes go to the honest reporters who showed up, never to the asker.

## Prompt safety

Everything reporters or askers write is untrusted. It reaches the model only through:

- **sanitizing**: invisible and bidirectional control characters are removed from what is quoted, and the delimiter prefixes `BEGIN_UNTRUSTED_` / `END_UNTRUSTED_` inside data are rewritten;
- **hash-bound fences**: the fence tag is the SHA-256 of the very text it fences, so a quoted line cannot carry a delimiter with the real tag (that would need a text that contains its own hash);
- **single-line answers**: answers are whitespace-collapsed at reveal, so none can fake another `A<n>:` line;
- **instructions first**: the prompt states the rules before the data and says data lines are never delimiters.

None of this is relied on alone: the final defence is that other validators must independently reproduce the same winners and flags, and that the contract, not the model, applies the majority rule.

## Ledger

`deposit_credit` is the only payable method. Rewards and stakes are moved out of a caller's credit into locked totals; settlement moves them back into credits. The contract asserts conservation on every settlement (`credited == reward + locked`) and exposes `get_accounting` (`solvent`, `unallocated_balance`, `balance_shortfall`) so anyone can audit it. Because only `deposit_credit` is payable, there is no reverted payable call that could trap attached GEN outside the books.

## Threat model

| Threat | Defence | Residual risk |
| --- | --- | --- |
| Reporter copies another's commitment | commitment binds the reporter address and question key | none |
| Reporter changes answer after seeing others | sealed until `commit_by`; reveal must match | may skip the reveal and forfeit the stake |
| Instruction injected in an answer | fences, flagging, denominator rule, validator agreement | a model that is fooled in all validators the same way |
| Leader publishes a ruling that contradicts the winners | the ruling is derived by contract code from the validated winners; results carrying claim or ruling text are rejected | none for the ruling; the model-written `rationale` is commentary only |
| Winner hides text in the ruling (bidirectional or zero-width characters) | those characters are removed from every published answer; the stored answer and its commitment are untouched | none |
| Asker tries to profit from failing questions | forfeited stakes never go to the asker unless nobody honest is left | none |
| Griefer blocks a majority | needs half of the revealed answers; costs fees; stakes are refunded | cheap if the question attracts few reporters |
| Slot squatting (commit then withdraw) | each slot costs gas; the asker can open a new question | question may end `quorum_not_reached` |
| Sybil majority / bribery | stakes, reporter cap, forfeiture to the honest | Chorus is not a defence against a bribed majority: size stake and reward accordingly |
| Subjective or ambiguous question | suitability gate, refunds when no majority | gate is a filter, not a boundary |
| Stranger burns adjudication budget | only asker or a revealed reporter may adjudicate | a reporter can still spend the budget |
| Model outage or garbage output | failed attempt, cooldown, bounded budget, `close_question` | slower resolution |
