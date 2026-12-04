import { initLayout } from '../layout.js';
import { $, fmtGEN, esc, ICON } from '../util.js';
import { views } from '../contract.js';
import { mountHero } from '../hero.js';
import { qCard, tickCountdowns } from '../qcard.js';
import { CHAPTERS } from '../chapters.js';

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
import { mountPlayer } from '../player.js';
const player = mountPlayer({ video: $('#demo-video'), play: $('#demo-play'), list: $('#chapters') });
$('#watch').addEventListener('click', () => setTimeout(() => player.start(), 700));
if (!CHAPTERS.length) $('#demo-grid').style.gridTemplateColumns = '1fr';
