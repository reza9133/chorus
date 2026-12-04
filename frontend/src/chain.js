// Real Studionet transport built on genlayer-js. Loaded lazily so static pages stay light.
// The demo build (vite --mode demo) swaps this file for src/demo/mockchain.js.
import { CONTRACT_ADDRESS, CHAIN } from './config.js';
import { sleep } from './util.js';

let libP;
const lib = () => (libP ??= (async () => {
  const [core, chains, types] = await Promise.all([import('genlayer-js'), import('genlayer-js/chains'), import('genlayer-js/types')]);
  return { createClient: core.createClient, chain: chains.studionet, TransactionStatus: types.TransactionStatus };
})());

let readClientP;
const readClient = () => (readClientP ??= lib().then(({ createClient, chain }) => createClient({ chain, endpoint: CHAIN.rpc })));

const TRANSIENT = /429|502|503|504|Bad gateway|Too Many Requests|rate limit|timed out|Failed to fetch|NetworkError|invalid JSON/i;
async function retry(fn, tries = 4) {
  let last;
  for (let i = 0; i < tries; i++) {
    try { return await fn(); } catch (e) {
      last = e; if (!TRANSIENT.test(String(e?.message || e)) || i === tries - 1) throw e;
      await sleep(1200 * (i + 1));
    }
  }
  throw last;
}

// Studionet allows about 60 requests/minute per IP: serialize reads and cache briefly.
let queue = Promise.resolve();
const cache = new Map();
const keyOf = (fn, args) => fn + JSON.stringify(args, (k, v) => (typeof v === 'bigint' ? v.toString() : v));

export function read(fn, args = [], { ttl = 4000, fresh = false } = {}) {
  const key = keyOf(fn, args);
  const hit = cache.get(key);
  if (!fresh && hit && Date.now() - hit.t < ttl) return hit.p;
  const run = async () => {
    const c = await readClient();
    const out = await retry(() => c.readContract({ address: CONTRACT_ADDRESS, functionName: fn, args }));
    await sleep(120);
    return out;
  };
  const p = queue.then(run, run);
  queue = p.catch(() => {});
  cache.set(key, { t: Date.now(), p });
  p.catch(() => cache.delete(key));
  return p;
}
export const clearCache = () => cache.clear();

async function rpc(method, params) {
  const r = await fetch(CHAIN.rpc, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ jsonrpc: '2.0', id: Date.now(), method, params }) });
  if (!r.ok) throw new Error(`${method}: HTTP ${r.status}`);
  const j = await r.json(); if (j.error) throw new Error(j.error.message || JSON.stringify(j.error));
  return j.result;
}
export const getBalance = async (addr) => BigInt(await retry(() => rpc('eth_getBalance', [addr, 'latest'])));
export async function fund(addr, amountWei) {
  try { await rpc('sim_fundAccount', [addr, Number(amountWei) > Number.MAX_SAFE_INTEGER ? amountWei.toString() : Number(amountWei)]); }
  catch { await rpc('sim_fundAccount', [addr, '0x' + amountWei.toString(16)]); }
}

const dig = (o, path) => path.reduce((a, k) => (a == null ? undefined : a[k]), o);
const safe = (o) => { try { return JSON.stringify(o, (k, v) => (typeof v === 'bigint' ? v.toString() : v)); } catch { return ''; } };

/** Reads the execution outcome the way the live runner does: the leader receipt decides, not the consensus vote. */
export function interpret(receipt) {
  const leader = dig(receipt, ['consensus_data', 'leader_receipt', 0, 'execution_result']) ?? dig(receipt, ['consensusData', 'leaderReceipt', 0, 'executionResult']);
  const top = receipt?.txExecutionResultName ?? receipt?.tx_execution_result_name;
  const failed = String(leader || '').toUpperCase() === 'ERROR' || String(top || '').toUpperCase() === 'FINISHED_WITH_ERROR';
  const label = `${receipt?.statusName ?? receipt?.status_name ?? ''} ${receipt?.resultName ?? receipt?.result_name ?? ''}`;
  const undetermined = /UNDETERMINED|DISAGREE/i.test(label);
  const m = safe(receipt).match(/\[(?:EXPECTED|ERROR)\][^"\\]{0,240}/);
  const reason = m ? m[0].trim() : '';
  let message = '';
  if (undetermined) message = 'The validators could not agree on this call (UNDETERMINED). Nothing changed on chain, so you can retry right away.';
  else if (failed) message = reason ? reason.replace(/^\[(EXPECTED|ERROR)\]\s*/, '') : 'The contract rejected this call.';
  return { ok: !failed && !undetermined, undetermined, reason: message };
}

function friendly(e) {
  const msg = String(e?.shortMessage || e?.details || e?.message || e);
  if (e?.code === 4001 || /user rejected|User denied|ACTION_REJECTED/i.test(msg)) return new Error('You rejected the request in your wallet.');
  if (/insufficient funds|exceeds the balance|not enough/i.test(msg)) return new Error('Not enough GEN in your wallet to pay the network fee. Get test GEN on the Account page.');
  return new Error(msg.length > 300 ? msg.slice(0, 300) + '…' : msg);
}

/** Sends one write through the user's wallet. Studio v0.123 / Consensus v0.6 requires explicit fees. */
export async function send(fn, args = [], { value = 0n, account, provider, onStep } = {}) {
  const { createClient, chain, TransactionStatus } = await lib();
  const client = createClient({ chain, endpoint: CHAIN.rpc, account, provider });
  onStep?.('fees');
  let fees;
  try { fees = await client.estimateTransactionFeesForWrite({ address: CONTRACT_ADDRESS, functionName: fn, args, value }); }
  catch (e) { console.warn('[chorus] write simulation failed, using the generic fee estimate', e); fees = await client.estimateTransactionFees(); }
  onStep?.('sign');
  let hash;
  try {
    hash = await client.writeContract({
      address: CONTRACT_ADDRESS, functionName: fn, args, value,
      fees: { distribution: fees.distribution, messageAllocations: fees.messageAllocations, feeValue: fees.feeValue },
    });
  } catch (e) { throw friendly(e); }
  onStep?.('consensus', hash);
  const receipt = await client.waitForTransactionReceipt({ hash, status: TransactionStatus.ACCEPTED, interval: 3000, retries: 240 });
  clearCache();
  return { hash, receipt, ...interpret(receipt) };
}
