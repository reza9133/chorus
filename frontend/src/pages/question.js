import { initLayout } from '../layout.js';
import { $, $$, esc, fmtGEN, fmtDate, fmtDuration, nowSec, params, wei, sameAddr, short, ICON, addrHtml, spinner, copyText, isAddr } from '../util.js';
import { LIMITS, explorerAddress } from '../config.js';
import { wallet, onWallet } from '../wallet.js';
import { views, tx, phaseOf } from '../contract.js';
import { runTx, toast, modal, statusBadge, withLoading, topbar } from '../ui.js';
import { newSalt, commitment, normalizeAnswer, codepoints, visible } from '../commit.js';
import { vault } from '../vault.js';
import { tickCountdowns } from '../qcard.js';

initLayout({ page: 'explore' }); tickCountdowns();
const { asker, id } = params();
let B = null, lastKey = '', lastPhase = '';

const OUTCOME = {
  in_majority: ['In majority', 'ok'], outvoted_stake_forfeited: ['Outvoted · stake forfeited', 'bad'], excluded_instruction_attempt: ['Excluded · instruction attempt', 'bad'],
  unrevealed_stake_forfeited: ['Never revealed · stake forfeited', 'bad'], refunded_no_ruling: ['Refunded · no ruling', 'warn'], withdrawn_stake_refunded: ['Withdrawn · refunded', 'neutral'],
};
const SETTLEMENT = { majority_ruling: 'Majority ruling', no_majority: 'No majority', quorum_not_reached: 'Quorum not reached', adjudication_deadline_passed: 'Adjudication deadline passed', adjudication_budget_exhausted: 'Adjudication budget exhausted', cancelled_before_any_commit: 'Cancelled before any commitment' };
const REASON = { inconclusive_assessment: 'The validators’ last assessment was inconclusive (confidence below 80). It counted against the budget; you can try again after the cooldown.', consensus_execution_failure: 'The validators could not reach consensus on the last attempt.', invalid_consensus_result: 'The last consensus result was malformed and was discarded.' };

const myReport = () => (wallet.account && B ? B.reports.find((r) => sameAddr(r.reporter, wallet.account)) : null);
const isAsker = () => !!wallet.account && !!B && sameAddr(wallet.account, B.question.asker);

async function load(fresh = false) {
  if (!isAddr(asker) || !id) { $('#qhead').innerHTML = notFound('This link is missing the asker address or question id.'); return; }
  try {
    const b = await views.bundle(asker, id, { fresh, ttl: 3000 });
    const rep = (k, v) => (typeof v === 'bigint' ? v.toString() : v);
    const sig = JSON.stringify(b, rep);
    const changed = !B || JSON.stringify(B, rep) !== sig; B = b;
    if (changed) renderAll(); else renderAction();
  } catch (e) {
    if (!B) $('#qhead').innerHTML = /not found/i.test(e.message) ? notFound('No question with this id exists for that asker on this contract.') : `<div class="container" style="padding:50px 0"><div class="alert err">${ICON.warn}<div><b>Could not read the question</b><p>${esc(e.message)}</p><button class="btn sm" onclick="location.reload()">Try again</button></div></div></div>`;
  }
}
const notFound = (m) => `<div class="container" style="padding:60px 0"><div class="card empty">${ICON.info}<h3>Question not found</h3><p>${esc(m)}</p><a class="btn primary" href="explore.html">Browse questions</a></div></div>`;

/* ---------- rendering ---------- */
function stageIndex(q, ph) { if (q.status !== 'open') return 5; return { commit: 1, reveal: 2, adjudicate: 3, closable: 3 }[ph.key]; }
function renderAll() {
  const q = B.question, ph = phaseOf(q); lastPhase = ph.key;
  document.title = `${q.text.slice(0, 60)} · Chorus`;
  const si = stageIndex(q, ph);
  const stages = [['Opened', q.created_at], ['Commit', q.commit_by], ['Reveal', q.reveal_by], ['Adjudicate', q.adjudicate_by], ['Settled', null]];
  $('#qhead').innerHTML = `<section class="q-hero"><div class="container"><div class="crumbs"><a href="index.html">Home</a> / <a href="explore.html">Explore</a> / ${esc(q.question_id)}</div>
    <div class="q-top">${statusBadge(q.status, q.status === 'open')}${q.status === 'open' ? `<span class="badge neutral">${esc(ph.label)}</span>` : `<span class="badge neutral">${esc(SETTLEMENT[q.settlement] || ph.label)}</span>`}<span class="badge neutral">answer shape: ${esc(q.shape)}</span></div>
    <h1>${esc(q.text)}</h1>
    <div class="q-meta"><span>Asked by ${addrHtml(q.asker, { link: true })}</span><span>id <b class="mono">${esc(q.question_id)}</b></span><span>opened ${fmtDate(q.created_at)}</span><button class="btn sm" id="share">Copy link</button><button class="btn sm ghost" id="refresh">↻ Refresh</button></div>
    <div class="timeline">${stages.map(([l, t], i) => `<div class="tl ${i < si ? 'done' : i === si ? 'now' : ''}"><i>${i < si ? ICON.check.replace('<svg', '<svg width="14" height="14"') : i + 1}</i>${l}<small>${t ? fmtDate(t) : q.status !== 'open' ? esc(SETTLEMENT[q.settlement] || q.status) : '—'}</small></div>`).join('')}</div></div></section>`;
  $('#share').onclick = async () => { await copyText(location.href); toast('Link copied.', 'ok', 2200); };
  $('#refresh').onclick = (e) => withLoading(e.currentTarget, () => load(true));
  $('#qbody').style.display = '';
  $('#qleft').innerHTML = outcomeCard() + detailsCard() + tallyCard() + reportsCard();
  renderAction();
}
function outcomeCard() {
  const q = B.question; const rev = Number(q.revealed_count);
  if (q.status === 'resolved') {
    const pct = rev ? Math.round((Number(q.support) / rev) * 100) : 0;
    return `<div class="ruling-card reveal in"><span class="badge resolved">Ruling</span><div class="big">${esc(q.ruling)}</div>
      <div class="muted">Supported by <b style="color:var(--ink)">${q.support} of ${rev}</b> revealed answers (${pct}%) — a strict majority. Validator confidence ${q.confidence}/100.</div><div class="meter"><i style="width:${pct}%"></i></div>
      ${q.rationale ? `<p style="margin:10px 0 0;font-size:.92rem"><b>Referee’s rationale:</b> ${esc(q.rationale)}</p>` : ''}<p class="muted" style="font-size:.82rem;margin:10px 0 0">Reward and forfeited stakes (${fmtGEN(wei(q.forfeited_wei), 6)} GEN) were credited to the winners’ ledger balances.</p></div>`;
  }
  if (q.status === 'undecided') return `<div class="alert warn">${ICON.warn}<div><b>Closed without a ruling — ${esc(SETTLEMENT[q.settlement] || q.settlement)}</b><p>The reward (${fmtGEN(wei(q.reward_returned_wei), 6)} GEN) returned to the asker. Honest reporters were refunded; only reporters who never revealed or were flagged forfeited.${q.rationale ? ` Referee’s note: ${esc(q.rationale)}` : ''}</p></div></div>`;
  if (q.status === 'cancelled') return `<div class="alert info">${ICON.info}<div><b>Cancelled by the asker</b><p>No reporter had committed, so the reward returned to the asker’s credit.</p></div></div>`;
  return '';
}
function detailsCard() {
  const q = B.question; const kv = (k, v) => `<div><dt>${k}</dt><dd>${v}</dd></div>`;
  return `<div class="card"><h3>Details</h3><dl class="kv" style="margin:0">
    ${kv('Reward', `${fmtGEN(wei(q.reward_wei), 6)} GEN`)}${kv('Stake per reporter', `${fmtGEN(wei(q.stake_wei), 6)} GEN`)}${kv('Reporters', `${q.report_count} committed · ${q.revealed_count} revealed<br><span class="muted">needs ${q.min_reporters}–${q.max_reporters}</span>`)}
    ${kv('Commit closes', fmtDate(q.commit_by))}${kv('Reveal closes', fmtDate(q.reveal_by))}${kv('Adjudication until', fmtDate(q.adjudicate_by))}
    ${kv('Suitability gate', `${esc(q.gate_note || '—')}<br><span class="muted">confidence ${q.gate_confidence}/100 · shape ${esc(q.shape)}</span>`)}
    ${kv('Adjudication budget', `${q.adjudication_calls}/${LIMITS.maxAdjudicationCalls} calls · ${q.attempts}/${LIMITS.maxAssessments} assessments`)}${kv('Forfeited stakes', `${fmtGEN(wei(q.forfeited_wei), 6)} GEN`)}</dl>
    ${q.reason && q.status === 'open' ? `<div class="alert warn" style="margin:16px 0 0">${ICON.warn}<div><b>Last adjudication attempt</b><p>${esc(REASON[q.reason] || q.reason)}</p></div></div>` : ''}</div>`;
}
function tallyCard() {
  if (!B.tally?.length) return '';
  const rev = Number(B.question.revealed_count);
  return `<div class="card"><h3>What the validators grouped</h3><p class="muted" style="font-size:.9rem">Answers that assert the same claim, in any language. A group needs <b>more than ${rev / 2}</b> of ${rev} revealed answers to win.</p>
    ${B.tally.map((g) => `<div style="padding:14px 0;border-top:1px solid var(--line)"><div class="q-top"><span class="group-tag">Group ${g.group}</span><b>${g.members.length} answer${g.members.length > 1 ? 's' : ''}</b>${g.members.length * 2 > rev ? '<span class="badge resolved">majority</span>' : ''}</div><p style="margin:8px 0 0;font-family:var(--serif);font-size:1.12rem">${esc(g.claim)}</p></div>`).join('')}</div>`;
}
function reportsCard() {
  const rows = B.reports.map((r) => {
    const me = sameAddr(r.reporter, wallet.account); const oc = OUTCOME[r.outcome];
    const ans = r.status === 'revealed' ? esc(r.answer) : r.status === 'withdrawn' ? '<span class="muted">withdrawn</span>' : `<span class="sealed" title="${esc(r.commitment)}">${ICON.lock} sealed · <span class="mono">${esc(short(r.commitment, 8, 4))}</span></span>`;
    return `<tr><td>${r.index + 1}</td><td>${addrHtml(r.reporter)}${me ? ' <span class="badge open">you</span>' : ''}</td><td>${statusBadge(r.status === 'revealed' ? 'resolved' : r.status === 'withdrawn' ? 'cancelled' : 'open').replace(/>[a-z]+</, `>${r.status}<`)}</td>
      <td style="min-width:200px">${ans}${r.claim ? `<div class="muted" style="font-size:.8rem;margin-top:4px">→ ${esc(r.claim)}</div>` : ''}</td><td>${r.group ? `<span class="group-tag">${r.group}</span>` : '—'}</td>
      <td>${oc ? `<span class="badge ${oc[1]} outcome">${oc[0]}</span>` : '<span class="muted">pending</span>'}</td><td style="text-align:right;white-space:nowrap">${wei(r.payout_wei) > 0n ? `<b style="color:var(--ok)">+${fmtGEN(wei(r.payout_wei), 6)}</b>` : wei(r.stake_wei) > 0n ? fmtGEN(wei(r.stake_wei), 6) : '—'}</td></tr>`;
  }).join('');
  return `<div class="card" style="padding:0;overflow:hidden"><div style="padding:22px 26px 6px"><h3>Reporters</h3><p class="muted" style="font-size:.9rem">Answers stay sealed until the reveal window. Stake or payout in GEN.</p></div>
    <div class="table-wrap" style="border:0;border-radius:0"><table><thead><tr><th>#</th><th>Reporter</th><th>Status</th><th>Answer</th><th>Group</th><th>Outcome</th><th style="text-align:right">GEN</th></tr></thead><tbody>${rows || `<tr><td colspan="7" class="muted" style="text-align:center;padding:30px">No commitments yet.</td></tr>`}</tbody></table></div></div>`;
}

/* ---------- action panel ---------- */
function actionKey() {
  const q = B.question, m = myReport(); return [wallet.status, wallet.account, wallet.chainId, q.status, phaseOf(q).key, m?.status, q.report_count, q.revealed_count, q.attempts, q.adjudication_calls].join('|');
}
function renderAction(force = false) {
  const k = actionKey(); if (!force && k === lastKey) return; lastKey = k;
  const q = B.question, now = nowSec(), ph = phaseOf(q, now), mine = myReport(), asker_ = isAsker();
  const box = (title, inner) => `<div class="card"><h3>${title}</h3>${inner}</div>`;
  let html;
  if (wallet.status !== 'connected') html = box('Take part', `<p class="muted">Connect a wallet to answer, reveal or adjudicate this question.</p><button class="btn primary" id="a-connect">Connect wallet</button>`);
  else if (q.status !== 'open') {
    html = box('Your position', mine ? `<p>You ${mine.status === 'withdrawn' ? 'withdrew your commitment.' : `committed an answer. Outcome: <b>${esc((OUTCOME[mine.outcome] || ['pending'])[0])}</b>${wei(mine.payout_wei) > 0n ? `, payout <b>${fmtGEN(wei(mine.payout_wei), 6)} GEN</b>` : ''}.`}</p>` : asker_ ? '<p>You asked this question.</p>' : '<p class="muted">You did not take part in this question.</p>')
      + `<a class="btn primary" href="account.html">Withdraw credit on Account →</a>`;
  } else if (ph.key === 'commit') {
    if (asker_) html = box('You asked this question', `<p class="muted">The asker cannot answer their own question. Reporters have until <b>${fmtDate(q.commit_by)}</b> to commit.</p>${Number(q.report_count) === 0 ? '<button class="btn danger" id="a-cancel">Cancel question &amp; reclaim reward</button>' : '<p class="muted" style="font-size:.88rem">Cancelling is only possible while no one has committed.</p>'}`);
    else if (mine && mine.status === 'committed') html = box('Your answer is sealed', `<div class="alert ok">${ICON.lock}<div>Your commitment is on chain. Keep your salt safe — you need it to reveal.</div></div><p class="muted">Reveal opens <b>${fmtDate(q.commit_by)}</b>. You may withdraw your commitment and stake until then.</p><div class="btn-row"><a class="btn" href="vault.html">My sealed answers</a><button class="btn danger" id="a-withdraw">Withdraw commitment</button></div>`);
    else if (mine) html = box('Withdrawn', '<p class="muted">You withdrew your commitment; your stake went back to your credit.</p>');
    else if (Number(q.report_count) >= Number(q.max_reporters)) html = box('Question is full', '<p class="muted">The maximum number of reporters has committed.</p>');
    else html = box('Seal your answer', `<p class="muted">Answer in your own words and any language. Staking <b>${fmtGEN(wei(q.stake_wei), 6)} GEN</b>. Only a SHA-256 hash goes on chain until the reveal.</p>
      <div class="field"><label for="ans">Your answer <span class="counter" id="acount">0 / 240</span></label><textarea id="ans" maxlength="400" placeholder="Type the answer you expect most others to give…"></textarea></div>
      <button class="btn primary" id="a-commit" style="width:100%">Seal &amp; stake</button><p class="muted" style="font-size:.8rem;margin:12px 0 0">Closes in <b class="countdown" data-until="${q.commit_by}">${fmtDuration(Number(q.commit_by) - now)}</b>. You win by saying what a strict majority also says.</p>`);
  } else if (ph.key === 'reveal') {
    if (mine && mine.status === 'committed') {
      const v = vault.find(q.asker, q.question_id, wallet.account);
      html = box('Reveal your answer', `<p class="muted">The reveal window closes in <b class="countdown" data-until="${q.reveal_by}">${fmtDuration(Number(q.reveal_by) - now)}</b>. If you do not reveal you forfeit your stake.</p>
        ${v ? `<div class="alert info">${ICON.lock}<div>Found your sealed answer and salt in this browser.</div></div>` : `<div class="alert warn">${ICON.warn}<div>No saved salt in this browser. Paste your answer and salt below (see your backup file).</div></div>`}
        <div class="field"><label for="r-ans">Answer</label><textarea id="r-ans" maxlength="400">${esc(v?.answer || '')}</textarea></div><div class="field"><label for="r-salt">Salt</label><input type="text" id="r-salt" value="${esc(v?.salt || '')}" spellcheck="false"></div>
        <button class="btn primary" id="a-reveal" style="width:100%">Reveal answer</button>`);
    } else if (mine?.status === 'revealed') html = box('Revealed', `<div class="alert ok">${ICON.check.replace('<svg', '<svg width="18" height="18"')}<div>Your answer is public. Waiting for the reveal window to close, then adjudication.</div></div><p class="muted" style="font-size:.88rem">Closes in <b class="countdown" data-until="${q.reveal_by}">${fmtDuration(Number(q.reveal_by) - now)}</b></p>`);
    else html = box('Reveal window', `<p class="muted">${asker_ ? 'Reporters are revealing their answers.' : mine ? 'Your commitment was withdrawn.' : 'Committing is closed; you can watch the reveals.'} Closes in <b class="countdown" data-until="${q.reveal_by}">${fmtDuration(Number(q.reveal_by) - now)}</b>.</p>`);
  } else {
    const quorum = Number(q.revealed_count) >= Number(q.min_reporters);
    const exhausted = Number(q.adjudication_calls) >= LIMITS.maxAdjudicationCalls || Number(q.attempts) >= LIMITS.maxAssessments;
    const expired = now >= Number(q.adjudicate_by);
    const eligible = asker_ || mine?.status === 'revealed';
    const cool = Number(q.retry_at) - now;
    if (!quorum || exhausted || expired) html = box('Ready to close', `<p class="muted">${!quorum ? `Only ${q.revealed_count} of the required ${q.min_reporters} reporters revealed, so no ruling is possible.` : expired ? 'The adjudication deadline has passed.' : 'The adjudication budget is spent.'} Anyone can close the question; nobody is punished for dissent.</p><button class="btn primary" id="a-close" style="width:100%">Close question</button>`);
    else html = box('Adjudicate', `<p class="muted">Validators will group the ${q.revealed_count} revealed answers by meaning and flag any that instruct the referee. A group wins with a strict majority of all revealed answers.</p>
      ${eligible ? '' : `<div class="alert info">${ICON.info}<div>Only the asker or a reporter with a revealed answer may request adjudication.</div></div>`}
      ${cool > 0 ? `<div class="alert warn">${ICON.warn}<div>Cooldown active: <b class="countdown" data-until="${q.retry_at}">${fmtDuration(cool)}</b> until the next attempt.</div></div>` : ''}
      <div class="progress-line" title="Adjudication calls used">${Array.from({ length: LIMITS.maxAdjudicationCalls }, (_, i) => `<i class="${i < Number(q.adjudication_calls) ? 'on' : ''}"></i>`).join('')}</div><p class="muted" style="font-size:.8rem">${q.adjudication_calls}/${LIMITS.maxAdjudicationCalls} calls · ${q.attempts}/${LIMITS.maxAssessments} assessments · until ${fmtDate(q.adjudicate_by)}</p>
      <button class="btn primary" id="a-adjudicate" style="width:100%" ${eligible && cool <= 0 ? '' : 'disabled'}>Adjudicate with validators</button>`);
  }
  if (wallet.wrongNetwork && wallet.status === 'connected') html = `<div class="alert warn">${ICON.warn}<div>Your wallet is on the wrong network. Switch to Studionet to act on this question.</div></div>` + html;
  const keep = Object.fromEntries(['ans', 'r-ans', 'r-salt'].map((i) => [i, $('#' + i)?.value]));
  $('#qaction').innerHTML = html;
  for (const [i, v] of Object.entries(keep)) { const el = $('#' + i); if (el && v) { el.value = v; el.dispatchEvent(new Event('input')); } }
  wireAction();
}

function wireAction() {
  const on = (id, fn) => { const el = $('#' + id); if (el) el.onclick = (e) => fn(e.currentTarget).catch((err) => { if (!/Connect your wallet/.test(err.message)) toast(esc(err.message), 'err'); }); };
  const q = B.question; const me = wallet.account;
  on('a-connect', async () => document.dispatchEvent(new CustomEvent('chorus:connect')));
  const ans = $('#ans'); if (ans) ans.oninput = () => { const n = codepoints(normalizeAnswer(ans.value)); $('#acount').textContent = `${n} / 240`; $('#acount').classList.toggle('over', n > 240); };
  const after = async (res) => { if (res?.ok) { await load(true); } };
  on('a-cancel', async () => after(await runTx({ title: 'Cancel question', intro: 'Your reward returns to your ledger credit.', call: (o) => tx.cancel(q.question_id, o) })));
  on('a-close', async () => after(await runTx({ title: 'Close question', intro: 'Settling without a ruling. Nobody is punished for dissent.', call: (o) => tx.close(q.asker, q.question_id, o) })));
  on('a-adjudicate', async () => { const r = await runTx({ title: 'Adjudicating', intro: 'Validators read every revealed answer and agree on who said the same thing.', aiNote: 'The leader asks its model to partition the answers; every validator repeats the analysis and must reproduce the exact winning group and flagged set. This can take a minute or two.', call: (o) => tx.adjudicate(q.asker, q.question_id, o) }); await load(true); if (r.ok) { const nb = B.question; toast(nb.status === 'resolved' ? 'Ruling published on chain.' : nb.status === 'undecided' ? 'Closed without a ruling.' : 'Attempt recorded. See the status for details.', nb.status === 'resolved' ? 'ok' : 'info'); } });
  on('a-withdraw', async () => { const r = await runTx({ title: 'Withdraw commitment', intro: 'Your stake returns to your ledger credit. Your slot stays used.', call: (o) => tx.withdrawCommit(q.asker, q.question_id, o) }); if (r.ok) { vault.update(q.asker, q.question_id, me, { state: 'withdrawn' }); await load(true); } });
  on('a-reveal', async () => {
    const answer = normalizeAnswer($('#r-ans').value), salt = $('#r-salt').value.trim(); const m = myReport();
    if (!answer || !salt) throw new Error('Enter both the answer and the salt.');
    const local = await commitment(q.asker, q.question_id, me, answer, salt);
    if (local.toLowerCase() !== String(m.commitment).toLowerCase()) throw new Error('This answer and salt do not match your sealed commitment. Check spelling, spacing and the salt — nothing was sent.');
    const r = await runTx({ title: 'Reveal answer', intro: 'The contract recomputes your commitment from the answer and salt.', call: (o) => tx.reveal(q.asker, q.question_id, answer, salt, o) });
    if (r.ok) { vault.update(q.asker, q.question_id, me, { state: 'revealed' }); await load(true); }
  });
  on('a-commit', async (btn) => {
    const answer = normalizeAnswer($('#ans').value);
    if (!answer || codepoints(answer) > LIMITS.maxAnswer || !visible(answer)) throw new Error('Answer must be 1–240 visible characters.');
    const salt = newSalt(); const c = await commitment(q.asker, q.question_id, me, answer, salt); const stake = wei(q.stake_wei);
    const credit = await views.credit(me, { fresh: true });
    if (credit < stake) { const d = await runTx({ title: 'Deposit stake', intro: `Your credit (${fmtGEN(credit, 6)} GEN) is below the stake. Depositing <b>${fmtGEN(stake - credit, 6)} GEN</b>.`, call: (o) => tx.deposit(stake - credit, o) }); if (!d.ok) return; }
    vault.save({ asker: q.asker, questionId: q.question_id, reporter: me, answer, salt, commitment: c, state: 'pending', question: q.text });
    let r; try { r = await runTx({ title: 'Seal your answer', intro: 'Only the SHA-256 commitment is sent. Your answer and salt stay in this browser until you reveal.', call: (o) => tx.commit(q.asker, q.question_id, c, o) }); } catch (e) { vault.remove(q.asker, q.question_id, me); throw e; }
    if (!r.ok) { vault.remove(q.asker, q.question_id, me); return; }
    vault.update(q.asker, q.question_id, me, { state: 'committed', txHash: r.hash }); await load(true); backupModal(answer, salt);
  });
}
function backupModal(answer, salt) {
  const m = modal(`<h3>Your answer is sealed</h3><div class="alert warn">${ICON.warn}<div><b>Save your salt now.</b><p>You need it to reveal. Without it you forfeit your stake. It is stored in this browser; a backup file is safer.</p></div></div>
    <div class="field"><span class="label">Answer</span><div class="addr" style="font-family:var(--sans)">${esc(answer)}</div></div>
    <div class="field"><span class="label">Salt</span><div class="addr" style="word-break:break-all">${esc(salt)} <button class="copy" data-copy="${esc(salt)}">${ICON.copy}</button></div></div>
    <div class="btn-row"><button class="btn primary" id="dl">Download backup</button><button class="btn" id="ok">I saved it</button></div>`, { dismissible: false });
  $('#dl', m.el).onclick = () => { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([vault.exportJSON()], { type: 'application/json' })); a.download = 'chorus-vault-backup.json'; a.click(); };
  $('#ok', m.el).onclick = m.close;
}

onWallet(() => { if (B) renderAction(); }); document.addEventListener('visibilitychange', () => { if (!document.hidden) load(); });
setInterval(() => { if (!B) return; const ph = phaseOf(B.question).key; if (ph !== lastPhase) { lastPhase = ph; renderAll(); } }, 1000);
setInterval(() => { if (!document.hidden && B?.question.status === 'open') load(); }, 15000);
load(true);
