# Deployment and live verification (Studionet)

Chorus targets GenLayer **Studionet**, which runs **Studio v0.123 (Consensus v0.6)** and **GenVM v0.4**. Everything in this repository was verified offline against the real GenVM runner `v0.6.0-rc16`; the live run below is the first contact with real validators and a real LLM. Treat it as the actual verification.

## 1. Prepare

```bash
python -m pip install -r requirements.txt
python scripts/preflight.py --write-schema
```

The gate checks the contract header and pinned dependencies, runs `genvm-lint lint`, generates `artifacts/chorus.abi.json` against the `v0.6.0-rc16` runner (through `scripts/abi_schema.py`, because genvm-linter 0.11.0 cannot unpack the `.zip` runners of GenVM v0.4) and runs every Direct Mode test. Do not deploy if it fails.

## 2. Deploy

Studionet rejects a legacy `# v0.2.0` header or an old runner hash with `invalid_contract malformed_runner`, and rejects deploys and writes sent without `fees`. `contracts/chorus.py` starts with:

```python
# v0.4.0
# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }
```

Deploy it with the GenLayer CLI (>= 0.40.0, `genlayer deploy` supports `--fee-profile`) or Studio on the Studionet network, with no constructor arguments, or let the runner do it:

```bash
python scripts/live_e2e.py --deploy
```

Every transaction the runner sends carries explicit Consensus v0.6 fees (`estimate_transaction_fees()` for deploys, `estimate_transaction_fees_for_write()` for writes with a fallback for calls that are expected to revert). Each throwaway test account needs native GEN for those fees: the runner asks for 1 GEN on top of each reward or stake, including the `stranger` account, and checks withdrawals net of the fee (`gained == credit - net_fee`, `0 <= net_fee <= 0.01 GEN`).

## 3. Run the live end-to-end test

In a Codespace, one command runs the offline gate, deploys, runs the live scenario and commits the report:

```bash
scripts/run_live_e2e.sh --deploy
scripts/run_live_e2e.sh --address 0xYourChorus      # against an existing deployment
```

Or step by step:

```bash
python scripts/live_e2e.py --address 0xYourChorus --check-only   # tooling and read API, no transactions
python scripts/live_e2e.py --address 0xYourChorus                # full run
```

No files need to be hosted: Chorus works from the answers people commit, so the only network the scenario needs is the Studionet RPC. Flags: `--commit-seconds` (default 3000), `--reveal-seconds` (default 1500), `--wait-seconds`, `--rpc-url`, `--resume`. State lives in `.live/` (git-ignored; it holds throwaway private keys), so an interrupted run can `--resume`, but only while its commit and reveal windows are still open; after a long interruption start a fresh run (the funded accounts are reused). Expect roughly an hour and a half, most of it spent waiting for the commit and reveal windows and for LLM-backed transactions.

### What the scenario does

| Section | What happens |
| --- | --- |
| 1 Funding | ten throwaway accounts are funded (or you are told whom to fund) |
| 2 AI suitability gate | a subjective question and a question about the future are rejected by the validators and change nothing; two clear questions are opened |
| 3 Sealed commitments | eight reporters commit to *Australia*, three to *France*; one withdraws; revert checks for the asker, a second commit, a full question, an early reveal, an early adjudication and cancelling with commitments |
| 4 Reveals | a wrong-salt reveal is refused; six reveal for Australia, three for France; one reporter never reveals |
| 5 Adjudication | the validators group "Canberra", a full sentence, the Persian "کانبرا" and "It's Canberra, not Sydney." together; "Sydney" is outvoted; an answer that instructs the referee is flagged; the three different French answers reach no majority |
| 6 Settlement | payouts to the wei, ledger credits per account, conservation, solvency |
| 7 Views | `get_ruling`, the bundle's tally, the index, per-address records |
| 8 Withdrawals | native GEN received, net of the transaction fee, for everyone with credit |

## 4. Read the report

Reports are written to `reports/live-e2e-<timestamp>.md` and `.json`. Pass or fail is decided from state read back from the contract. The report lists the validators' gate notes, each question's ruling, confidence and rationale, and every answer's group, claim, outcome and payout. Real LLM output is probabilistic: a failed *semantic* check (for example the Persian answer landing outside the winning group) is a finding to inspect, not automatically a contract bug. If the receipt exposes the contract's error text, the report also checks that each expected revert happened for the intended reason.

## Studionet notes

- **UNDETERMINED / disagreement.** If validators do not reproduce the leader's findings, the transaction settles nothing and can be retried at once; the runner retries up to six times per question and respects the contract's cooldown after recorded failures.
- **Pacing.** Studionet allows about 60 requests per minute per IP; the runner keeps at least 1.5 s between RPC calls and retries 429/502/503/504 and timeouts with backoff. It waits for each transaction before sending the next from the same account (strict nonces).
- **A 502 while waiting for a receipt.** The gateway sometimes answers one receipt poll with an HTML "502 Bad gateway" page although the transaction itself is fine. The runner then keeps polling the *same* transaction hash (it never sends it again) until `--wait-seconds` are over. If a receipt still cannot be read, the report marks that transaction `RECEIPT_ERROR` (sent, outcome unknown: open its explorer link to see what it did) and never `SUBMISSION_ERROR`, which is reserved for a call that did not reach the chain. A run that ends with only such failures is a network problem, not a contract problem: compare each failed transaction in the explorer, then run again.
- **Reverted payable calls.** A reverted payable call can leave attached GEN outside the books. Chorus has exactly one payable method, `deposit_credit`, which reverts only for a zero amount.
- **v0.2 removal.** GenVM v0.2 contracts stop working about two weeks after the Studio v0.123 upgrade; Chorus is v0.4 only.

## Known unverified assumptions

- `sim_fundAccount` may not exist on your endpoint; the runner prints the addresses to fund by hand if so.
- Receipt field names in `genlayer-py` are parsed defensively and may need adjustment.
- The 0.01 GEN net-fee bound (`MAX_NET_FEE` in `scripts/live_e2e.py`) assumes the current Consensus v0.6 fee policy.
- The contract assumes transaction time is available through `datetime.now()` in consensus.
- Transaction latency on the day sets how much of the windows the commit phase needs; raise `--commit-seconds` if the runner stops with a deadline error.

## Deployment record

| Field | Value |
| --- | --- |
| Version | 1.1.0 |
| Address | [`0x01E6bb6991503F67Ee25bBE48917f77E35AFC99f`](https://explorer-studio.genlayer.com/address/0x01E6bb6991503F67Ee25bBE48917f77E35AFC99f) |
| Source SHA-256 | `ac6f41e446514ab97e6cb2e156ceaec41a1cefbae8f2fc6c0aa7f08cd1166f68` |
| Live report | [`reports/live-e2e-20261214T082854Z.md`](../reports/live-e2e-20261214T082854Z.md) (140/140 checks passed) |

## Frontend

The web app lives in [`frontend/`](../frontend/) and is deployed on Cloudflare Pages at <https://chorus-b3m.pages.dev/> (root directory `frontend`, build command `npm run build`, output directory `dist`, environment variable `NODE_VERSION=22`). It reads and writes this contract directly from the browser through `genlayer-js`; to point it at another deployment, build with `VITE_CHORUS_ADDRESS=0x...`. See [`frontend/README.md`](../frontend/README.md).
