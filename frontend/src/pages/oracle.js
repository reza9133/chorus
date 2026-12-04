import { initLayout } from '../layout.js';
import { $, $$, esc, params, isAddr, ICON, spinner } from '../util.js';
import { CONTRACT_ADDRESS } from '../config.js';
import { wallet, onWallet } from '../wallet.js';
import { views } from '../contract.js';
import { statusBadge, withLoading } from '../ui.js';
import { qHref } from '../qcard.js';

initLayout({ page: 'oracle' });
const p = params(); if (p.asker) $('#asker').value = p.asker; if (p.id) $('#qid').value = p.id;
$('#mine').onclick = () => { if (wallet.account) $('#asker').value = wallet.account; else document.dispatchEvent(new CustomEvent('chorus:connect')); };
const SNIP = {
  js: () => `import { createClient } from "genlayer-js";\nimport { studionet } from "genlayer-js/chains";\n\nconst client = createClient({ chain: studionet });\nconst ruling = await client.readContract({\n  address: "${CONTRACT_ADDRESS}",\n  functionName: "get_ruling",\n  args: ["${$('#asker').value || '0xASKER…'}", "${$('#qid').value || 'question-id'}"],\n});\n\nif (ruling.resolved) {\n  console.log(ruling.ruling, ruling.support + "/" + ruling.revealed);\n}`,
  py: () => `# Illustrative: check the GenLayer docs for the cross-contract call syntax of your GenVM version.\nCHORUS = "${CONTRACT_ADDRESS}"\n\n# Inside a view or write method of your Intelligent Contract:\nruling = chorus.get_ruling("${$('#asker').value || '0xASKER…'}", "${$('#qid').value || 'question-id'}")\nif ruling["resolved"]:\n    claim = ruling["ruling"]      # shared claim of the winning group\n    strength = ruling["support"]  # answers in the winning group\n    total = ruling["revealed"]    # all revealed answers (the majority denominator)`,
  shape: () => JSON.stringify({ status: 'resolved', settlement: 'majority_ruling', resolved: true, ruling: 'Canberra is the capital of Australia.', support: 4, revealed: 6, question: 'What is the capital city of Australia?' }, null, 2),
};
let tab = 'js';
const drawSnip = () => { $('#snip').innerHTML = `<pre><code>${esc(SNIP[tab]())}</code></pre>`; $$('.tab').forEach((t) => t.classList.toggle('on', t.dataset.t === tab)); };
$('#tabs').onclick = (e) => { const t = e.target.closest('.tab'); if (t) { tab = t.dataset.t; drawSnip(); } };
['#asker', '#qid'].forEach((s) => $(s).addEventListener('input', drawSnip)); drawSnip(); onWallet(() => {});

async function lookup() {
  const asker = $('#asker').value.trim(), id = $('#qid').value.trim();
  if (!isAddr(asker) || !id) { $('#out').innerHTML = `<div class="alert err">${ICON.warn}<div>Enter a valid asker address and a question id.</div></div>`; return; }
  $('#out').innerHTML = `<div class="loading-block">${spinner('lg')}<span>Reading the ruling…</span></div>`;
  try {
    const r = await views.ruling(asker, id, { fresh: true });
    $('#out').innerHTML = `<div class="${r.resolved ? 'ruling-card' : 'card'}"><div class="q-top">${statusBadge(r.status)}<span class="badge neutral">${esc(r.settlement || 'unsettled')}</span><span class="badge ${r.resolved ? 'ok' : 'warn'}">resolved: ${r.resolved}</span></div>
      <p class="muted" style="margin:14px 0 4px">${esc(r.question)}</p>${r.resolved ? `<div class="big serif" style="font-size:1.6rem;line-height:1.3;margin:4px 0 10px">${esc(r.ruling)}</div><div class="meter"><i style="width:${r.revealed ? Math.round((r.support / r.revealed) * 100) : 0}%"></i></div><p class="muted" style="margin:0">${r.support} of ${r.revealed} revealed answers agree.</p>` : `<p style="margin:10px 0 0">No ruling exists${r.status === 'open' ? ' yet — the question is still open.' : '.'}</p>`}
      <div class="btn-row" style="margin-top:16px"><a class="btn sm" href="${qHref(asker, id)}">Open question</a></div></div><div class="card" style="margin-top:0"><h4>Raw response</h4><div class="jsonbox">${esc(JSON.stringify(r, null, 2))}</div></div>`;
  } catch (e) { $('#out').innerHTML = `<div class="alert err">${ICON.warn}<div><b>${/not found/i.test(e.message) ? 'Question not found' : 'Could not read'}</b><p>${esc(e.message)}</p></div></div>`; }
}
$('#f').onsubmit = (e) => { e.preventDefault(); withLoading($('#go'), lookup); };
if (isAddr(p.asker || '') && p.id) lookup();
