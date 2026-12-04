import { initLayout } from '../layout.js';
import { $, fmtGEN, esc, ICON } from '../util.js';
import { views } from '../contract.js';
import { mountHero } from '../hero.js';
import { qCard, tickCountdowns } from '../qcard.js';
import { CHAPTERS, VIDEO } from '../chapters.js';

initLayout({ page: 'home' });
mountHero($('#hero'));
tickCountdowns();

(async () => {
  try {
    const [count, acc] = await Promise.all([views.count(), views.accounting()]);
    $('#s-q').textContent = count; $('#s-r').textContent = fmtGEN(acc.rewards, 4); $('#s-s').textContent = fmtGEN(acc.stakes, 4);
    $('#s-l').innerHTML = acc.solvent ? '<span style="color:var(--ok)">Solvent ✓</span>' : `<span style="color:var(--err)">Shortfall</span>`;
  } catch { ['#s-q', '#s-r', '#s-s', '#s-l'].forEach((s) => ($(s).textContent = '—')); }
  try {
    const page = await views.list(0, 4);
    $('#latest-list').innerHTML = page.entries?.length ? page.entries.map(qCard).join('') : `<div class="card empty">${ICON.info}<p>No questions yet. Be the first to <a href="ask.html">ask one</a>.</p></div>`;
  } catch (e) { $('#latest-list').innerHTML = `<div class="alert err">${ICON.warn}<div><b>Could not read the contract</b><p>${esc(e.message)}</p></div></div>`; }
})();

/* video */
const v = $('#demo-video'); v.src = VIDEO.src; v.poster = VIDEO.poster;
const playBtn = $('#demo-play');
const start = () => { playBtn.style.display = 'none'; v.play(); };
playBtn.onclick = start; $('#watch').addEventListener('click', () => setTimeout(start, 600));
v.addEventListener('pause', () => { if (v.currentTime < 0.2) playBtn.style.display = ''; });
$('#chapters').innerHTML = CHAPTERS.map((c) => `<button class="chapter" data-t="${c.t}"><time>${Math.floor(c.t / 60)}:${String(c.t % 60).padStart(2, '0')}</time><b>${esc(c.title)}</b></button>`).join('');
$('#chapters').addEventListener('click', (e) => { const b = e.target.closest('.chapter'); if (b) { playBtn.style.display = 'none'; v.currentTime = +b.dataset.t; v.play(); } });
if (!CHAPTERS.length) $('#demo-grid').style.gridTemplateColumns = '1fr';
