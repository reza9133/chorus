import { initLayout } from '../layout.js';
import { $, $$, copyText, ICON } from '../util.js';

const page = location.pathname.split('/').pop().replace('.html', '') || 'docs';
initLayout({ page });

// Build the table of contents from h2/h3 and add scroll-spy.
const toc = $('#toc'); const heads = $$('.prose h2, .prose h3');
heads.forEach((h, i) => { if (!h.id) h.id = h.textContent.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'sec' + i; });
toc.innerHTML = '<h6>On this page</h6>' + heads.map((h) => `<a href="#${h.id}" class="${h.tagName === 'H3' ? 'sub' : ''}">${h.textContent}</a>`).join('');
const links = $$('#toc a');
const spy = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { links.forEach((l) => l.classList.toggle('on', l.getAttribute('href') === '#' + e.target.id)); } }), { rootMargin: '-90px 0px -70% 0px' });
heads.forEach((h) => spy.observe(h));

// Copy button on every code block.
$$('.prose pre').forEach((pre) => {
  pre.style.position = 'relative';
  const b = document.createElement('button'); b.className = 'copy'; b.innerHTML = ICON.copy; b.title = 'Copy code'; b.style.cssText = 'position:absolute;right:10px;top:10px;color:#9AA0B8';
  b.onclick = async () => { await copyText(pre.innerText); b.innerHTML = ICON.check; setTimeout(() => (b.innerHTML = ICON.copy), 1100); }; pre.appendChild(b);
});
