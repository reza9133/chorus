import { initLayout } from '../layout.js';
import { $, $$, esc, short, ICON, fmtDate, sameAddr, addrHtml } from '../util.js';
import { wallet, onWallet } from '../wallet.js';
import { vault } from '../vault.js';
import { toast, statusBadge } from '../ui.js';
import { qHref } from '../qcard.js';

initLayout({ page: 'vault' });
const STATE = { pending: ['neutral', 'pending'], committed: ['open', 'sealed'], revealed: ['resolved', 'revealed'], withdrawn: ['cancelled', 'withdrawn'] };
function draw() {
  let rows = vault.all();
  if ($('#mineonly').checked && wallet.account) rows = rows.filter((e) => sameAddr(e.reporter, wallet.account));
  $('#list').innerHTML = rows.length ? `<div class="grid" style="gap:16px">${rows.map((e, i) => {
    const [cls, label] = STATE[e.state] || STATE.pending;
    return `<div class="card" data-i="${i}"><div class="q-top"><span class="badge ${cls}">${label}</span><span class="muted" style="font-size:.84rem">saved ${fmtDate(Math.floor(e.createdAt / 1000))}</span><span class="addr" style="margin-left:auto">reporter ${esc(short(e.reporter, 6, 4))}</span></div>
      <h4 style="margin:10px 0 12px;font-family:var(--serif);font-size:1.2rem">${esc(e.question || e.questionId)}</h4>
      <div class="row2"><div><span class="label">Answer</span><div class="secret" data-s>${esc(e.answer)}</div></div><div><span class="label">Salt</span><div class="secret mono" data-s style="word-break:break-all">${esc(e.salt)}</div></div></div>
      <div class="mono muted" style="font-size:.76rem;margin:12px 0;word-break:break-all">commitment ${esc(e.commitment)}</div>
      <div class="btn-row"><a class="btn primary sm" href="${qHref(e.asker, e.questionId)}">${e.state === 'committed' ? 'Open to reveal' : 'Open question'}</a><button class="btn sm" data-copy="${esc(e.salt)}">Copy salt</button><button class="btn sm danger" data-rm="${i}">Remove</button></div></div>`;
  }).join('')}</div>` : `<div class="card empty">${ICON.lock}<h3>No sealed answers${wallet.account && $('#mineonly').checked ? ' for this wallet' : ''} yet</h3><p>When you answer a question, your answer and salt appear here.</p><a class="btn primary" href="explore.html">Find a question to answer</a></div>`;
  $$('[data-s]').forEach((el) => (el.onclick = () => el.classList.toggle('show')));
  $$('[data-rm]').forEach((b) => (b.onclick = () => {
    const e = rows[Number(b.dataset.rm)];
    if (confirm('Remove this entry from the vault? If the answer is still sealed on chain you will not be able to reveal it.')) { vault.remove(e.asker, e.questionId, e.reporter); draw(); }
  }));
}
$('#mineonly').onchange = draw; onWallet(draw);
$('#export').onclick = () => { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([vault.exportJSON()], { type: 'application/json' })); a.download = 'chorus-vault-backup.json'; a.click(); };
const doImport = async (f) => { try { const n = vault.importJSON(await f.text()); toast(`Imported ${n} new entr${n === 1 ? 'y' : 'ies'}.`, 'ok'); draw(); } catch (e) { toast(esc(e.message), 'err'); } };
$('#import').onchange = (e) => e.target.files[0] && doImport(e.target.files[0]);
const drop = $('#drop');
['dragover', 'dragenter'].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.add('over'); }));
['dragleave', 'drop'].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.remove('over'); }));
drop.addEventListener('drop', (e) => e.dataTransfer.files[0] && doImport(e.dataTransfer.files[0]));
draw();
