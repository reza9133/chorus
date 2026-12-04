// EIP-6963 multi-wallet discovery + EIP-1193 session handling.
// No global `window.ethereum` assumptions: every wallet announces itself, the user picks one.
import { CHAIN } from './config.js';

const STORE = 'chorus:wallet:v1';
const found = new Map(); // uuid -> { info, provider }
const subs = new Set();
let started = false;
let detach = null;

export const wallet = {
  status: 'disconnected', // disconnected | connecting | connected
  account: null,
  chainId: null,
  provider: null,
  info: null,
  get wrongNetwork() { return this.status === 'connected' && this.chainId !== CHAIN.id; },
  get ready() { return this.status === 'connected' && this.chainId === CHAIN.id; },
};

export const listProviders = () => {
  const list = [...found.values()];
  if (!list.length && typeof window !== 'undefined' && window.ethereum) {
    // Legacy fallback for wallets that have not adopted EIP-6963 yet.
    list.push({ info: { uuid: 'legacy-injected', name: 'Browser wallet', rdns: 'legacy.injected', icon: legacyIcon() }, provider: window.ethereum });
  }
  return list;
};
const legacyIcon = () => 'data:image/svg+xml;utf8,' + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="8" fill="#ECECFF"/><path d="M8 11h16v11a2 2 0 0 1-2 2H10a2 2 0 0 1-2-2zM8 11l2-3h12l2 3" fill="none" stroke="#1311F0" stroke-width="2"/><circle cx="20" cy="17" r="1.6" fill="#1311F0"/></svg>');

export function onWallet(fn) { subs.add(fn); return () => subs.delete(fn); }
const emit = () => subs.forEach((f) => { try { f(wallet); } catch (e) { console.error(e); } });
const hexToInt = (h) => (typeof h === 'string' ? parseInt(h, 16) : Number(h));
const saved = () => { try { return JSON.parse(localStorage.getItem(STORE) || 'null'); } catch { return null; } };

export function startDiscovery() {
  if (started) return; started = true;
  window.addEventListener('eip6963:announceProvider', (e) => {
    const d = e.detail; if (!d?.info?.uuid || !d.provider) return;
    found.set(d.info.uuid, d); emit();
  });
  window.dispatchEvent(new Event('eip6963:requestProvider'));
}

/** Silent re-connect (no popup) when the user previously connected on this site. */
export async function restore() {
  const s = saved(); if (!s) return;
  await new Promise((r) => setTimeout(r, 350)); // give wallets time to announce
  const entry = listProviders().find((p) => p.info.rdns === s.rdns || p.info.uuid === s.uuid);
  if (!entry) return;
  try {
    const accounts = await entry.provider.request({ method: 'eth_accounts' });
    if (accounts?.length) await adopt(entry, accounts[0]);
  } catch { /* stay disconnected */ }
}

async function adopt(entry, account) {
  detach?.();
  wallet.provider = entry.provider; wallet.info = entry.info; wallet.account = account;
  wallet.chainId = hexToInt(await entry.provider.request({ method: 'eth_chainId' }));
  wallet.status = 'connected';
  const onAcc = (accs) => { if (!accs?.length) return hardReset(); wallet.account = accs[0]; emit(); };
  const onChain = (c) => { wallet.chainId = hexToInt(c); emit(); };
  const onDisc = () => hardReset();
  entry.provider.on?.('accountsChanged', onAcc);
  entry.provider.on?.('chainChanged', onChain);
  entry.provider.on?.('disconnect', onDisc);
  detach = () => {
    entry.provider.removeListener?.('accountsChanged', onAcc);
    entry.provider.removeListener?.('chainChanged', onChain);
    entry.provider.removeListener?.('disconnect', onDisc);
    detach = null;
  };
  localStorage.setItem(STORE, JSON.stringify({ rdns: entry.info.rdns, uuid: entry.info.uuid }));
  emit();
}

export async function connect(uuid) {
  const entry = listProviders().find((p) => p.info.uuid === uuid);
  if (!entry) throw new Error('Wallet not found. Reload the page and try again.');
  wallet.status = 'connecting'; emit();
  try {
    const accounts = await entry.provider.request({ method: 'eth_requestAccounts' });
    if (!accounts?.length) throw new Error('The wallet did not return an account.');
    await adopt(entry, accounts[0]);
  } catch (e) {
    wallet.status = 'disconnected'; emit();
    if (e?.code === 4001) throw new Error('Connection request was rejected in the wallet.');
    throw e;
  }
}

function hardReset() {
  detach?.();
  Object.assign(wallet, { status: 'disconnected', account: null, chainId: null, provider: null, info: null });
  localStorage.removeItem(STORE); emit();
}

/** Real disconnect: drops listeners and local session, and asks the wallet to revoke site permission (EIP-2255). */
export async function disconnect() {
  const p = wallet.provider;
  hardReset();
  try { await p?.request({ method: 'wallet_revokePermissions', params: [{ eth_accounts: {} }] }); } catch { /* not supported by every wallet */ }
}

/** Ask the wallet to switch to Studionet, adding the network first when it is unknown. */
export async function switchNetwork() {
  if (!wallet.provider) throw new Error('Connect a wallet first.');
  const params = {
    chainId: CHAIN.hex, chainName: CHAIN.walletName, rpcUrls: [CHAIN.rpc],
    nativeCurrency: { name: 'GEN Token', symbol: CHAIN.symbol, decimals: CHAIN.decimals },
    blockExplorerUrls: [CHAIN.explorer],
  };
  try {
    await wallet.provider.request({ method: 'wallet_switchEthereumChain', params: [{ chainId: CHAIN.hex }] });
  } catch (e) {
    if (e?.code === 4001) throw new Error('Network switch was rejected in the wallet.');
    try {
      await wallet.provider.request({ method: 'wallet_addEthereumChain', params: [params] });
      await wallet.provider.request({ method: 'wallet_switchEthereumChain', params: [{ chainId: CHAIN.hex }] }).catch(() => {});
    } catch (e2) {
      if (e2?.code === 4001) throw new Error('Adding the Studionet network was rejected in the wallet.');
      throw e2;
    }
  }
  wallet.chainId = hexToInt(await wallet.provider.request({ method: 'eth_chainId' }));
  emit();
  if (wallet.chainId !== CHAIN.id) throw new Error('The wallet is still on a different network.');
}
