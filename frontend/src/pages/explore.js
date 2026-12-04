import { initLayout } from '../layout.js';
import { $, $$, esc, ICON } from '../util.js';
import { views } from '../contract.js';
import { qCard, tickCountdowns } from '../qcard.js';
import { withLoading } from '../ui.js';

initLayout({ page: 'explore' }); tickCountdowns();
const PAGE = 10; let all = [], offset = 0, total = 0, hasMore = false, filter = 'all', term = '';

function draw() {
  const t = term.toLowerCase();
  const rows = all.filter((q) => (filter === 'all' || q.status === filter) && (!t || [q.text, q.question_id, q.asker].some((s) => String(s).toLowerCase().includes(t))));
  $('#list').innerHTML = rows.length ? rows.map(qCard).join('') : `<div class="card empty">${ICON.info}<p>${all.length ? 'No loaded question matches this filter.' : 'No questions yet.'} <a href="ask.html">Ask the first one</a>.</p></div>`;
  $('#summary').textContent = `Showing ${rows.length} of ${all.length} loaded · ${total} on chain`;
  $('#more').style.display = hasMore ? '' : 'none';
}
async function load(first = false) {
  try {
    const p = await views.list(offset, PAGE);
    total = Number(p.total); hasMore = !!p.has_more; offset += p.entries.length; all = all.concat(p.entries); draw();
  } catch (e) {
    if (first) $('#list').innerHTML = `<div class="alert err">${ICON.warn}<div><b>Could not read the contract</b><p>${esc(e.message)}</p><button class="btn sm" id="retry">Try again</button></div></div>`, ($('#retry').onclick = () => load(true));
    else throw e;
  }
}
$('#filters').onclick = (e) => { const b = e.target.closest('.chip'); if (!b) return; $$('.chip').forEach((c) => c.classList.toggle('on', c === b)); filter = b.dataset.f; draw(); };
$('#search').oninput = (e) => { term = e.target.value.trim(); draw(); };
$('#more').onclick = (e) => withLoading(e.currentTarget, () => load());
load(true);
