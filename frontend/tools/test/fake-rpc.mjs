// Minimal fake Studionet JSON-RPC used to test the REAL chain path (genlayer-js) offline.
// It answers gen_call with calldata-encoded results and logs every other method so the flow can be inspected.
import http from 'node:http';
import { abi } from 'genlayer-js';
const enc = (v) => '0x' + Buffer.from(abi.calldata.encode(v)).toString('hex');
const now = Math.floor(Date.now() / 1000);
const A = '0xa11ce000000000000000000000000000000a11ce';
const question = new Map(Object.entries({
  question_id: 'q-test', asker: A, text: 'What is the capital city of Australia?', shape: 'name', gate_note: 'ok', gate_confidence: 95n,
  reward_wei: 10n ** 16n, stake_wei: 10n ** 15n, min_reporters: 3n, max_reporters: 6n, report_count: 1n, revealed_count: 0n,
  created_at: BigInt(now - 60), commit_by: BigInt(now + 3600), reveal_by: BigInt(now + 7200), adjudicate_by: BigInt(now + 7200 + 259200),
  status: 'open', settlement: '', ruling: '', support: 0n, adjudication_calls: 0n, attempts: 0n, retry_at: 0n, confidence: 0n, rationale: '', reason: '', forfeited_wei: 0n, reward_returned_wei: 0n,
}));
const report = new Map(Object.entries({ reporter: '0xb0b0000000000000000000000000000000000b0b', index: 0n, commitment: '0x' + 'ab'.repeat(32), status: 'committed', outcome: '', answer: '', claim: '', group: 0n, committed_at: BigInt(now), revealed_at: 0n, stake_wei: 10n ** 15n, payout_wei: 0n }));
const results = {
  get_question_count: 1n,
  get_available_credit: 3n * 10n ** 15n,
  get_accounting: new Map(Object.entries({ total_credits: 3n * 10n ** 15n, total_locked_rewards: 10n ** 16n, total_locked_stakes: 10n ** 15n, accounted_liabilities: 14n * 10n ** 15n, contract_balance: 14n * 10n ** 15n, unallocated_balance: 0n, balance_shortfall: 0n, solvent: true })),
  list_questions: new Map(Object.entries({ total: 1n, offset: 0n, has_more: false, entries: [new Map([...question].filter(([k]) => ['question_id', 'text', 'status', 'settlement', 'reward_wei', 'stake_wei', 'report_count', 'revealed_count', 'max_reporters', 'created_at', 'commit_by', 'reveal_by', 'ruling'].includes(k)).concat([['asker', A]]))] })),
  get_question_bundle: new Map(Object.entries({ question, reports: [report], tally: [] })),
  get_ruling: new Map(Object.entries({ status: 'open', settlement: '', resolved: false, ruling: '', support: 0n, revealed: 0n, question: 'What is the capital city of Australia?' })),
  get_record: new Map(Object.entries({ owner: A, questions_asked: 2n, questions_resolved: 1n, questions_undecided: 0n, questions_cancelled: 0n, answers_committed: 0n, answers_withdrawn: 0n, answers_revealed: 0n, in_majority: 0n, outvoted: 0n, excluded: 0n, unrevealed: 0n, reward_escrowed_wei: 10n ** 16n, earned_wei: 0n, forfeited_wei: 0n, majority_rate_bps: 0n })),
};
const names = Object.keys(results).sort((a, b) => b.length - a.length);
const log = [];
http.createServer((req, res) => {
  res.setHeader('Access-Control-Allow-Origin', '*'); res.setHeader('Access-Control-Allow-Headers', '*'); res.setHeader('Access-Control-Allow-Methods', '*');
  if (req.method === 'OPTIONS') { res.end(); return; }
  if (req.url === '/log') { res.setHeader('content-type', 'application/json'); res.end(JSON.stringify(log)); return; }
  let body = ''; req.on('data', (c) => (body += c)); req.on('end', () => {
    const reply = (id, result, error) => { res.setHeader('content-type', 'application/json'); res.end(JSON.stringify({ jsonrpc: '2.0', id, ...(error ? { error } : { result }) })); };
    let msg; try { msg = JSON.parse(body); } catch { return reply(null, null, { code: -32700, message: 'parse' }); }
    const one = (m) => {
      log.push(m.method);
      if (m.method === 'gen_call') {
        const data = String(m.params?.[0]?.data || ''); const raw = Buffer.from(data.replace(/^0x/, ''), 'hex').toString('latin1');
        const name = names.find((n) => raw.includes(n));
        return name ? { jsonrpc: '2.0', id: m.id, result: { data: enc(results[name]), status: { code: 0, message: 'ok' } } } : { jsonrpc: '2.0', id: m.id, error: { code: -1, message: 'fake: unknown view' } };
      }
      if (m.method === 'eth_getBalance') return { jsonrpc: '2.0', id: m.id, result: '0x' + (5n * 10n ** 18n).toString(16) };
      if (m.method === 'sim_getFeeConfig') return { jsonrpc: '2.0', id: m.id, result: { enabled: true, policy: { genPerTimeUnit: '1000000000000', storageUnitPrice: '1000000', receiptGasPrice: '1000000000', timeUnitOverlayBps: '0' } } };
      if (m.method === 'eth_getTransactionCount') return { jsonrpc: '2.0', id: m.id, result: '0x1' };
      if (m.method === 'eth_estimateGas') return { jsonrpc: '2.0', id: m.id, result: '0x30d40' };
      if (m.method === 'eth_gasPrice') return { jsonrpc: '2.0', id: m.id, result: '0x3b9aca00' };
      if (m.method === 'eth_chainId') return { jsonrpc: '2.0', id: m.id, result: '0xf22f' };
      return { jsonrpc: '2.0', id: m.id, error: { code: -32601, message: 'fake: method not implemented: ' + m.method } };
    };
    const out = Array.isArray(msg) ? msg.map(one) : one(msg);
    res.setHeader('content-type', 'application/json'); res.end(JSON.stringify(out));
  });
}).listen(4555, '127.0.0.1', () => console.log('fake rpc on 4555'));
