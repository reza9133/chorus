import '@fontsource-variable/inter/index.css';
import './styles/base.css';
import './styles/components.css';
import './styles/pages.css';
import { $, $$, esc, short, ICON, gradientFor, fmtGEN, spinner } from './util.js';
import { CHAIN, CONTRACT_ADDRESS, LINKS, explorerAddress } from './config.js';
import { wallet, onWallet, startDiscovery, restore, listProviders, connect, disconnect, switchNetwork } from './wallet.js';
import { modal, toast, wireGlobal, withLoading } from './ui.js';
import { getBalance } from './contract.js';

const NAV = [
  ['explore', 'Explore', 'explore.html'],
  ['ask', 'Ask', 'ask.html'],
  ['vault', 'My answers', 'vault.html'],
  ['oracle', 'Oracle', 'oracle.html'],
  ['docs', 'Docs', null],
  ['demo', 'Demo', 'demo.html'],
];
const DOCS = [['docs', 'Guide', 'Concepts, rules and walkthroughs', 'docs.html'], ['api', 'Contract API', 'Every method, argument and error', 'api.html'], ['security', 'Design & security', 'Equivalence principle and threat model', 'security.html']];

function header(page) {
  const nav = NAV.map(([k, label, href]) => (href
    ? `<a href="${href}" class="${page === k ? 'active' : ''}">${label}</a>`
    : `<div class="dropdown"><button class="navlink ${['docs', 'api', 'security'].includes(page) ? 'active' : ''}" aria-haspopup="true">${label} <svg width="10" height="10" viewBox="0 0 10 10"><path d="M1 3l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.6"/></svg></button><div class="dropdown-menu">${DOCS.map(([k2, t, d, h]) => `<a href="${h}">${t}<small>${d}</small></a>`).join('')}</div></div>`)).join('');
  return `<header class="site-header"><div class="container header-in">
    <a class="brand" href="index.html" aria-label="Chorus home"><img src="logo.svg" alt="" width="38" height="38"><span>Chorus</span></a>
    <nav class="nav" id="nav" aria-label="Main">${nav}</nav>
    <div class="header-right"><span class="net-pill" id="netpill"><i></i><span>Studionet</span></span>
      <div class="wallet-wrap" id="walletwrap"></div>
      <button class="menu-btn" id="menubtn" aria-label="Menu"><svg width="20" height="20" viewBox="0 0 20 20"><path d="M3 6h14M3 10h14M3 14h14" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg></button></div>
  </div></header><div id="netbanner"></div>`;
}
function footer() {
  return `<footer class="site-footer"><div class="container"><div class="footer-grid">
    <div><a class="brand" href="index.html"><img src="logo.svg" alt="" width="36" height="36"><span>Chorus</span></a>
      <p class="muted" style="margin:14px 0 14px;max-width:330px">A semantic Schelling-point oracle for open-ended questions. The AI reads meaning; deterministic code moves money.</p>
      <div class="built-on">Built on <a href="${LINKS.genlayer}" target="_blank" rel="noopener"><img src="brand/genlayer-logo-black.svg" alt="GenLayer"></a></div></div>
    <div><h5>Product</h5><a href="explore.html">Explore questions</a><a href="ask.html">Ask a question</a><a href="vault.html">My sealed answers</a><a href="account.html">Account &amp; credit</a><a href="oracle.html">Oracle lookup</a></div>
    <div><h5>Documentation</h5><a href="docs.html">Guide</a><a href="api.html">Contract API</a><a href="security.html">Design &amp; security</a><a href="demo.html">Video demo</a></div>
    <div><h5>Project</h5><a href="${LINKS.github}" target="_blank" rel="noopener">GitHub repository</a><a href="${LINKS.x}" target="_blank" rel="noopener">@amirhp771 on X</a><a href="${LINKS.explorerContract}" target="_blank" rel="noopener">Contract on explorer</a><a href="${LINKS.genlayerDocs}" target="_blank" rel="noopener">GenLayer docs</a></div>
  </div><div class="footer-base"><span>Contract <span class="addr">${short(CONTRACT_ADDRESS, 8, 6)}<button class="copy" data-copy="${CONTRACT_ADDRESS}" aria-label="Copy contract address">${ICON.copy}</button></span> · ${CHAIN.name} (chain ${CHAIN.id})</span><span>Chorus reports agreement, not truth. Testnet software — use test GEN only.</span></div></div></footer>`;
}

/* ---------- wallet UI ---------- */
let menuOpen = false;
function renderWallet() {
  const w = $('#walletwrap'); if (!w) return;
  if (wallet.status === 'connected') {
    w.innerHTML = `<button class="btn wallet-btn" id="wbtn" aria-haspopup="true" aria-expanded="${menuOpen}"><span class="avatar" style="background:${gradientFor(wallet.account)}"></span><span class="mono" style="font-size:.86rem">${short(wallet.account, 6, 4)}</span></button>${menuOpen ? walletMenu() : ''}`;
    $('#wbtn').onclick = () => { menuOpen = !menuOpen; renderWallet(); };
    if (menuOpen) wireMenu();
  } else {
    w.innerHTML = `<button class="btn primary wallet-btn ${wallet.status === 'connecting' ? 'is-loading' : ''}" id="wbtn">Connect wallet</button>`;
    $('#wbtn').onclick = openConnect;
  }
}
function walletMenu() {
  const wrong = wallet.chainId !== CHAIN.id;
  return `<div class="wallet-menu" id="wmenu"><div class="wm-head"><span class="avatar" style="background:${gradientFor(wallet.account)}"></span><div><b>${short(wallet.account, 8, 6)}</b><small>${esc(wallet.info?.name || 'Wallet')}</small></div>
    <button class="copy" data-copy="${wallet.account}" style="margin-left:auto" aria-label="Copy address">${ICON.copy}</button></div>
    <div class="wm-row"><span class="muted">Network</span><b style="color:${wrong ? 'var(--err)' : 'var(--ok)'}">${wrong ? `Chain ${wallet.chainId} (wrong)` : CHAIN.name}</b></div>
    <div class="wm-row"><span class="muted">Balance</span><b id="wbal">${spinner('sm')}</b></div>
    <div class="wm-actions">${wrong ? '<button class="btn primary" id="wswitch">Switch to Studionet</button>' : ''}
      <a class="btn" href="account.html">Account &amp; credit</a>
      <a class="btn" href="${explorerAddress(wallet.account)}" target="_blank" rel="noopener">View on explorer ${ICON.ext.replace('<svg', '<svg width="14" height="14"')}</a>
      <button class="btn danger" id="wdisc">Disconnect</button></div></div>`;
}
function wireMenu() {
  getBalance(wallet.account).then((b) => { const el = $('#wbal'); if (el) el.textContent = `${fmtGEN(b, 4)} GEN`; }).catch(() => { const el = $('#wbal'); if (el) el.textContent = '—'; });
  $('#wdisc').onclick = async (e) => { await withLoading(e.currentTarget, async () => { await disconnect(); }); menuOpen = false; toast('Wallet disconnected.', 'info'); };
  const sw = $('#wswitch'); if (sw) sw.onclick = (e) => doSwitch(e.currentTarget);
}
async function doSwitch(btn) {
  try { await withLoading(btn, switchNetwork); toast(`Switched to ${CHAIN.name}.`, 'ok'); }
  catch (e) { toast(esc(e.message), 'err'); }
}

export function openConnect() {
  startDiscovery();
  const draw = () => {
    const ps = listProviders();
    return ps.length
      ? `<p class="muted">Choose a wallet. Chorus finds installed wallets with <b>EIP-6963</b>, so it never fights over <code>window.ethereum</code>.</p><div class="provider-list">${ps.map((p) => `<button class="provider" data-uuid="${esc(p.info.uuid)}"><img src="${esc(p.info.icon)}" alt=""><span><b>${esc(p.info.name)}</b><small>${esc(p.info.rdns || '')}</small></span></button>`).join('')}</div>`
      : `<div class="alert warn">${ICON.warn}<div><b>No wallet detected</b><p>Install an EIP-6963 compatible browser wallet such as <a href="https://metamask.io/download/" target="_blank" rel="noopener">MetaMask</a> or <a href="https://rabby.io" target="_blank" rel="noopener">Rabby</a>, then reload this page.</p></div></div>`;
  };
  const m = modal(`<h3>Connect a wallet</h3><div id="plist">${draw()}</div><p class="muted" style="font-size:.84rem;margin:0">Chorus runs on <b>${CHAIN.name}</b> (chain ${CHAIN.id}). If your wallet is on another network you will be asked to switch.</p>`);
  const bind = () => $$('.provider', m.el).forEach((b) => (b.onclick = async () => {
    b.style.opacity = .6;
    try { await connect(b.dataset.uuid); m.close(); toast('Wallet connected.', 'ok'); } catch (e) { b.style.opacity = 1; toast(esc(e.message), 'err'); }
  }));
  bind();
  const off = onWallet(() => { if (!document.body.contains(m.el)) return off(); $('#plist', m.el).innerHTML = draw(); bind(); });
}

function banner() {
  const b = $('#netbanner'); if (!b) return;
  if (wallet.wrongNetwork) {
    b.innerHTML = `<div class="banner"><div class="container">${ICON.warn.replace('<svg', '<svg width="20" height="20"')}<span><strong>Wrong network.</strong> Your wallet is on chain ${wallet.chainId}; Chorus runs on ${CHAIN.name} (chain ${CHAIN.id}).</span><button class="btn primary sm" id="bswitch">Switch to Studionet</button></div></div>`;
    $('#bswitch').onclick = (e) => doSwitch(e.currentTarget);
  } else b.innerHTML = '';
  const p = $('#netpill');
  p.className = 'net-pill ' + (wallet.status === 'connected' ? (wallet.wrongNetwork ? 'bad' : 'ok') : '');
  $('span', p).textContent = wallet.wrongNetwork ? 'Wrong network' : 'Studionet';
}

export function initLayout({ page = '' } = {}) {
  document.body.insertAdjacentHTML('afterbegin', header(page));
  document.body.insertAdjacentHTML('beforeend', footer());
  $('#menubtn').onclick = () => $('#nav').classList.toggle('open');
  document.addEventListener('click', (e) => { if (menuOpen && !e.composedPath().includes($('#walletwrap'))) { menuOpen = false; renderWallet(); } });
  document.addEventListener('chorus:connect', openConnect);
  wireGlobal(); startDiscovery(); renderWallet(); banner();
  onWallet(() => { if (wallet.status !== 'connected') menuOpen = false; renderWallet(); banner(); });
  restore();
}
