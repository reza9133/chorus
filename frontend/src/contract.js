// Typed wrappers around the Chorus contract methods (see public/chorus.abi.json).
import { read, send, getBalance, fund } from './chain.js';
import { wei } from './util.js';

export { getBalance, fund };
const n = (v) => Number(v ?? 0);

export const views = {
  info: () => read('get_info', [], { ttl: 120000 }),
  async accounting() {
    const a = await read('get_accounting');
    return { credits: wei(a.total_credits), rewards: wei(a.total_locked_rewards), stakes: wei(a.total_locked_stakes), liabilities: wei(a.accounted_liabilities), balance: wei(a.contract_balance), unallocated: wei(a.unallocated_balance), shortfall: wei(a.balance_shortfall), solvent: !!a.solvent };
  },
  count: async () => n(await read('get_question_count')),
  list: (offset = 0, limit = 10) => read('list_questions', [BigInt(offset), BigInt(limit)]),
  bundle: (asker, id, o) => read('get_question_bundle', [asker, id], o),
  question: (asker, id, o) => read('get_question', [asker, id], o),
  ruling: (asker, id, o) => read('get_ruling', [asker, id], o),
  record: (addr, o) => read('get_record', [addr], o),
  async credit(addr, o) { return wei(await read('get_available_credit', [addr], o)); },
};

// Every write returns { hash, receipt, ok, undetermined, reason }.
export const tx = {
  deposit: (amount, o) => send('deposit_credit', [], { ...o, value: amount }),
  withdraw: (o) => send('withdraw_credit', [], o),
  open: (p, o) => send('open_question', [p.id, p.text, p.reward, p.stake, BigInt(p.min), BigInt(p.max), BigInt(p.commitBy), BigInt(p.revealBy)], o),
  cancel: (id, o) => send('cancel_question', [id], o),
  commit: (asker, id, commitment, o) => send('commit_answer', [asker, id, commitment], o),
  withdrawCommit: (asker, id, o) => send('withdraw_commit', [asker, id], o),
  reveal: (asker, id, answer, salt, o) => send('reveal_answer', [asker, id, answer, salt], o),
  adjudicate: (asker, id, o) => send('adjudicate_question', [asker, id], o),
  close: (asker, id, o) => send('close_question', [asker, id], o),
};

/** Where a question stands in time. Mirrors the contract's window checks. */
export function phaseOf(q, now = Math.floor(Date.now() / 1000)) {
  const s = q.status;
  if (s === 'cancelled') return { key: 'cancelled', label: 'Cancelled' };
  if (s === 'resolved') return { key: 'resolved', label: 'Resolved' };
  if (s === 'undecided') return { key: 'undecided', label: 'Closed without ruling' };
  const full = n(q.report_count) >= n(q.max_reporters);
  if (now < n(q.commit_by)) return { key: 'commit', label: full ? 'Committing (full)' : 'Committing', until: n(q.commit_by) };
  if (now < n(q.reveal_by)) return { key: 'reveal', label: 'Revealing', until: n(q.reveal_by) };
  const adjEnd = n(q.adjudicate_by ?? n(q.reveal_by) + 3 * 86400);
  if (now < adjEnd) return { key: 'adjudicate', label: 'Awaiting adjudication', until: adjEnd };
  return { key: 'closable', label: 'Ready to close' };
}
