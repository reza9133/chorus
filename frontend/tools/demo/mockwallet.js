// Injected into every page of the DEMO recording (never shipped with the site).
// A tiny simulated EIP-1193 wallet that announces itself with EIP-6963, shows approval popups,
// keeps its state in localStorage across page loads, and draws a visible cursor + caption bar for the video.
(() => {
  const K = '__mw';
  const A = (p) => '0x' + p + '0'.repeat(40 - 2 * p.length) + p;
  const st = Object.assign({ account: A('a11ce'), chainId: '0x1', connected: false, known: ['0x1'] }, JSON.parse(localStorage.getItem(K) || '{}'));
  const save = () => localStorage.setItem(K, JSON.stringify(st));
  const listeners = {};
  const emit = (ev, data) => (listeners[ev] || []).forEach((f) => { try { f(data); } catch (e) { console.error(e); } });

  const css = `
  .mw-pop{position:fixed;top:86px;right:22px;width:340px;background:#fff;border:1px solid #D3CDBB;border-radius:16px;box-shadow:0 24px 60px -16px rgba(20,22,31,.45);z-index:2147483000;font:14px/1.45 Inter,system-ui,sans-serif;color:#14161F;overflow:hidden;animation:mwin .25s ease}
  @keyframes mwin{from{opacity:0;transform:translateY(-10px) scale(.98)}}
  .mw-pop header{display:flex;align-items:center;gap:10px;padding:12px 16px;background:#F4F1E8;border-bottom:1px solid #E4E0D3;font-weight:700}
  .mw-pop header i{width:22px;height:22px;border-radius:7px;background:linear-gradient(135deg,#F6851B,#E2761B);display:inline-block}
  .mw-pop header small{margin-left:auto;font-weight:500;color:#6A6F84;font-size:11px}
  .mw-pop .b{padding:16px}.mw-pop h4{margin:0 0 6px;font:600 18px Georgia,serif}.mw-pop .row{display:flex;justify-content:space-between;padding:7px 0;border-top:1px solid #E4E0D3;font-size:13px}.mw-pop .row span:first-child{color:#6A6F84}
  .mw-pop footer{display:flex;gap:10px;padding:0 16px 16px}.mw-pop button{flex:1;border-radius:999px;padding:10px;font:600 14px Inter,sans-serif;cursor:pointer;border:1px solid #D3CDBB;background:#fff}.mw-pop button.ok{background:#1311F0;border-color:#1311F0;color:#fff}
  #demo-cursor{position:fixed;left:0;top:0;width:22px;height:22px;pointer-events:none;z-index:2147483600;transition:transform .05s linear;filter:drop-shadow(0 2px 3px rgba(0,0,0,.35))}
  #demo-click{position:fixed;width:34px;height:34px;margin:-17px 0 0 -17px;border-radius:50%;border:3px solid #1311F0;pointer-events:none;z-index:2147483599;opacity:0}
  #demo-click.go{animation:dc .5s ease-out}@keyframes dc{from{opacity:.9;transform:scale(.3)}to{opacity:0;transform:scale(1.6)}}
  `;
  const style = document.createElement('style'); style.textContent = css;

  const ask = (title, rows, label = 'Confirm') => new Promise((res, rej) => {
    const el = document.createElement('div'); el.className = 'mw-pop'; el.id = 'mw-pop';
    el.innerHTML = `<header><i></i>Demo Wallet <small>simulated</small></header><div class="b"><h4>${title}</h4>${rows.map(([a, b]) => `<div class="row"><span>${a}</span><span>${b}</span></div>`).join('')}</div><footer><button id="mw-reject">Reject</button><button class="ok" id="mw-ok">${label}</button></footer>`;
    document.body.appendChild(el);
    el.querySelector('#mw-ok').onclick = () => { el.remove(); res(); };
    el.querySelector('#mw-reject').onclick = () => { el.remove(); rej(Object.assign(new Error('User rejected the request.'), { code: 4001 })); };
  });
  const short = (a) => a.slice(0, 8) + '…' + a.slice(-5);
  const gen = (w) => (Number(BigInt(w || 0)) / 1e18).toString();
  const site = location.host || 'chorus';

  const provider = {
    isDemo: true,
    on(ev, f) { (listeners[ev] ||= []).push(f); return provider; },
    removeListener(ev, f) { listeners[ev] = (listeners[ev] || []).filter((x) => x !== f); return provider; },
    async request({ method, params = [] }) {
      switch (method) {
        case 'eth_chainId': return st.chainId;
        case 'eth_accounts': return st.connected ? [st.account] : [];
        case 'eth_requestAccounts': if (!st.connected) { await ask('Connect with Demo Wallet', [['Site', site], ['Account', short(st.account)]], 'Connect'); st.connected = true; save(); } return [st.account];
        case 'wallet_switchEthereumChain': {
          const id = params[0].chainId;
          if (!st.known.includes(id)) throw Object.assign(new Error('Unrecognized chain ID'), { code: 4902 });
          await ask('Allow this site to switch the network?', [['From', st.chainId === '0x1' ? 'Ethereum Mainnet' : 'Network ' + st.chainId], ['To', 'GenLayer Studio Network']], 'Switch network');
          st.chainId = id; save(); emit('chainChanged', id); return null;
        }
        case 'wallet_addEthereumChain': {
          const p = params[0];
          await ask('Add network', [['Name', p.chainName], ['Chain ID', parseInt(p.chainId, 16)], ['Currency', p.nativeCurrency.symbol], ['RPC', p.rpcUrls[0].replace('https://', '')]], 'Approve');
          if (!st.known.includes(p.chainId)) st.known.push(p.chainId); save(); return null;
        }
        case 'wallet_revokePermissions': st.connected = false; save(); emit('accountsChanged', []); return null;
        case 'eth_sendTransaction': {
          const t = params[0];
          await ask('Confirm transaction', [['Contract', short(t.to)], ['Method', t.chorusMethod || 'call'], ['Amount', gen(t.chorusValue) + ' GEN'], ['Network fee', '0.0002 GEN'], ['Network', 'GenLayer Studio']]);
          return '0x' + Array.from(crypto.getRandomValues(new Uint8Array(32)), (b) => b.toString(16).padStart(2, '0')).join('');
        }
        default: throw Object.assign(new Error('Unsupported method ' + method), { code: -32601 });
      }
    },
  };
  window.__mockWallet = {
    setAccount(a) { st.account = a; save(); emit('accountsChanged', [a]); },
    state: () => ({ ...st }),
  };
  const icon = (c) => 'data:image/svg+xml;utf8,' + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="8" fill="${c}"/><circle cx="16" cy="16" r="7" fill="#fff" opacity=".9"/><circle cx="16" cy="16" r="3" fill="${c}"/></svg>`);
  const announce = () => {
    [['demo-uuid-1', 'Demo Wallet', 'demo.wallet', '#F6851B'], ['demo-uuid-2', 'Sample Wallet', 'sample.wallet', '#6C5CE7']].forEach(([uuid, name, rdns, c]) =>
      window.dispatchEvent(new CustomEvent('eip6963:announceProvider', { detail: Object.freeze({ info: Object.freeze({ uuid, name, rdns, icon: icon(c) }), provider }) })));
  };
  window.addEventListener('eip6963:requestProvider', announce);

  document.addEventListener('DOMContentLoaded', () => {
    document.head.appendChild(style);
    const cur = document.createElement('div'); cur.id = 'demo-cursor'; cur.innerHTML = '<svg viewBox="0 0 24 24" width="22" height="22"><path d="M4 2l15 9-6.5 1.5L9 19z" fill="#14161F" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>';
    const clk = document.createElement('div'); clk.id = 'demo-click';
    document.body.append(cur, clk);
    document.addEventListener('mousemove', (e) => { cur.style.transform = `translate(${e.clientX - 3}px,${e.clientY - 2}px)`; });
    document.addEventListener('mousedown', (e) => { clk.style.left = e.clientX + 'px'; clk.style.top = e.clientY + 'px'; clk.classList.remove('go'); void clk.offsetWidth; clk.classList.add('go'); });
  });
  announce();
})();
