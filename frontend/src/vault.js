// Local vault of sealed answers. The salt is required for the reveal: losing it forfeits the stake.
import { sameAddr } from './util.js';
const KEY = 'chorus:vault:v1';
const read = () => { try { return JSON.parse(localStorage.getItem(KEY) || '[]'); } catch { return []; } };
const write = (v) => localStorage.setItem(KEY, JSON.stringify(v));
const same = (e, a, id, r) => sameAddr(e.asker, a) && e.questionId === id && sameAddr(e.reporter, r);

export const vault = {
  all: () => read(),
  forReporter: (r) => read().filter((e) => sameAddr(e.reporter, r)),
  find: (asker, id, reporter) => read().find((e) => same(e, asker, id, reporter)) || null,
  save(entry) {
    const all = read().filter((e) => !same(e, entry.asker, entry.questionId, entry.reporter));
    all.unshift({ createdAt: Date.now(), state: 'pending', ...entry }); write(all);
  },
  update(asker, id, reporter, patch) {
    write(read().map((e) => (same(e, asker, id, reporter) ? { ...e, ...patch } : e)));
  },
  remove(asker, id, reporter) { write(read().filter((e) => !same(e, asker, id, reporter))); },
  exportJSON: () => JSON.stringify({ app: 'chorus', version: 1, exportedAt: new Date().toISOString(), entries: read() }, null, 2),
  importJSON(text) {
    const data = JSON.parse(text);
    if (data?.app !== 'chorus' || !Array.isArray(data.entries)) throw new Error('This is not a Chorus vault backup.');
    let n = 0; const cur = read();
    for (const e of data.entries) {
      if (!e.asker || !e.questionId || !e.reporter || !e.answer || !e.salt || !e.commitment) continue;
      if (!cur.some((c) => same(c, e.asker, e.questionId, e.reporter))) { cur.push(e); n++; }
    }
    write(cur); return n;
  },
};
