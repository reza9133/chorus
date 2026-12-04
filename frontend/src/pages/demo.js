import { initLayout } from '../layout.js';
import { $, esc } from '../util.js';
import { CHAPTERS, VIDEO } from '../chapters.js';

initLayout({ page: 'demo' });
const v = $('#v'); v.src = VIDEO.src; v.poster = VIDEO.poster; $('#dl').href = VIDEO.src;
const play = $('#play'); play.onclick = () => { play.style.display = 'none'; v.play(); };
v.addEventListener('pause', () => { if (v.currentTime < 0.2) play.style.display = ''; });
const list = $('#chapters');
list.innerHTML = CHAPTERS.map((c) => `<button class="chapter" data-t="${c.t}"><time>${Math.floor(c.t / 60)}:${String(c.t % 60).padStart(2, '0')}</time><b>${esc(c.title)}</b></button>`).join('');
list.addEventListener('click', (e) => { const b = e.target.closest('.chapter'); if (b) { play.style.display = 'none'; v.currentTime = +b.dataset.t; v.play(); } });
v.addEventListener('timeupdate', () => { const cs = [...list.children]; let on = -1; cs.forEach((c, i) => { if (v.currentTime >= +c.dataset.t) on = i; }); cs.forEach((c, i) => c.classList.toggle('on', i === on)); });
