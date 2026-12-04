// Demo video player with chapters. Seeking (chapters and the progress bar) needs a server that answers HTTP Range requests.
// Hosts that do not (some CDNs, proxies, simple static servers) make the browser restart the video at 0:00, so the player
// probes for Range support and, when it is missing, downloads the file once into a Blob URL, which is always seekable.
import { CHAPTERS, VIDEO } from './chapters.js';
import { esc } from './util.js';

const mmss = (t) => `${Math.floor(t / 60)}:${String(t % 60).padStart(2, '0')}`;

export function mountPlayer({ video, play, list, download }) {
  video.src = VIDEO.src; video.poster = VIDEO.poster; video.preload = 'metadata';
  if (download) download.href = VIDEO.src;
  const label = Object.assign(document.createElement('em'), { className: 'lbl' });
  play.appendChild(label);

  list.innerHTML = CHAPTERS.map((c) => `<button class="chapter" data-t="${c.t}"><time>${mmss(c.t)}</time><b>${esc(c.title)}</b></button>`).join('');

  let rangeOk = null, blobUrl = null, blobP = null;
  const probe = fetch(VIDEO.src, { headers: { Range: 'bytes=0-1' }, cache: 'no-store' })
    .then((r) => { r.body?.cancel?.(); return r.status === 206; }).catch(() => false);

  async function loadBlob() {
    blobP ??= (async () => {
      // Separate URL + no-store: the <video> element may hold a lock on the cache entry of the normal URL.
      const r = await fetch(`${VIDEO.src}?full=${Date.now()}`, { cache: 'no-store' }); if (!r.ok) throw new Error('video download failed');
      const total = Number(r.headers.get('content-length')) || 0, reader = r.body.getReader(), parts = []; let got = 0;
      for (;;) { const { done, value } = await reader.read(); if (done) break; parts.push(value); got += value.length; if (total) label.textContent = `Loading video… ${Math.round((got / total) * 100)}%`; }
      blobUrl = URL.createObjectURL(new Blob(parts, { type: 'video/mp4' })); return blobUrl;
    })();
    return blobP;
  }
  async function useBlob() {
    if (video.src === blobUrl) return;
    const wasPaused = video.paused, t = video.currentTime;
    play.style.display = ''; play.classList.add('busy'); label.textContent = 'Loading video… 0%';
    try {
      const url = await loadBlob();
      video.src = url; await new Promise((res) => video.addEventListener('loadedmetadata', res, { once: true }));
      video.currentTime = t; if (!wasPaused) video.play().catch(() => {});
    } finally { play.classList.remove('busy'); label.textContent = ''; play.style.display = 'none'; }
  }
  async function ensureSeekable() {
    rangeOk ??= await probe;
    if (!rangeOk) await useBlob();
  }
  async function seek(t) {
    play.style.display = 'none'; await ensureSeekable();
    video.currentTime = t; video.play().catch(() => {});
    // Safety net: some proxies advertise Range but still break seeking.
    setTimeout(async () => { if (video.src !== blobUrl && Math.abs(video.currentTime - t) > 4 && video.currentTime < t) { rangeOk = false; await useBlob(); video.currentTime = t; video.play().catch(() => {}); } }, 1200);
  }
  async function start() {
    play.style.display = 'none'; await ensureSeekable(); video.play().catch(() => {});
  }

  play.onclick = start;
  list.addEventListener('click', (e) => { const b = e.target.closest('.chapter'); if (b) seek(Number(b.dataset.t)); });
  video.addEventListener('pause', () => { if (video.currentTime < 0.2) play.style.display = ''; });
  video.addEventListener('timeupdate', () => {
    const cs = [...list.children]; let on = -1;
    cs.forEach((c, i) => { if (video.currentTime >= Number(c.dataset.t)) on = i; });
    cs.forEach((c, i) => c.classList.toggle('on', i === on));
  });
  // When the visitor drags the native progress bar on a host without Range support, switch to the Blob once.
  video.addEventListener('seeked', () => { if (rangeOk === false && video.src !== blobUrl) useBlob(); });
  return { start, seek };
}
