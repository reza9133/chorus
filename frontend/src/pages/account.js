import { initLayout } from '../layout.js';
import { $, esc, fmtGEN, parseGEN, params, isAddr, sameAddr, ICON, short, spinner, addrHtml } from '../util.js';
import { CHAIN, explorerAddress } from '../config.js';
import { wallet, onWallet } from '../wallet.js';
import { views, tx, getBalance, fund } from '../contract.js';
import { runTx, toast, withLoading } from '../ui.js';

initLayout({ page: 'account' });
let target = isAddr(params().address) ? params().address : '';
const who = () => target || wallet.account || '';
$('#who').value = target;
$('#who').onchange = (e) => { const v = e.target.value.trim(); target = v === '' ? '' : v; if (target && !isAddr(target)) { toast('That is not a valid address.', 'err'); target = ''; } render(); };
onWallet(() => { if (!target) render(); });

const stat = (k, v, sub = '') => `<div class="stat"><b style="font-size:1.55rem">${v}</b><span>${k}</span>${sub ? `<div class="muted" style="font-size:.78rem;margin-top:2px">${sub}</div>` : ''}</div>`;
async function render() {
  const a = who();
  $('#whohint').textContent = a ? (target ? 'viewing another address' : 'your connected wallet') : '';
  if (!a) { $('#body').innerHTML = `<div class="card empty">${ICON.lock}<h3>Connect a wallet</h3><p>Connect to manage your credit, or paste any address above to read its record.</p><button class="btn primary" id="c">Connect wallet</button></div>`; $('#c').onclick = () => document.dispatchEvent(new CustomEvent('chorus:connect')); return; }
  $('#body').innerHTML = `<div class="loading-block">${spinner('lg')}<span>Reading the ledger…</span></div>`;
  const mine = sameAddr(a, wallet.account);
  let credit, rec, acc, bal = null;
  try { [credit, rec, acc] = await Promise.all([views.credit(a, { fresh: true }), views.record(a, { fresh: true }), views.accounting()]); } catch (e) { $('#body').innerHTML = `<div class="alert err">${ICON.warn}<div><b>Could not read the contract</b><p>${esc(e.message)}</p></div></div>`; return; }
  try { bal = await getBalance(a); } catch { /* optional */ }
  const r = rec; const rate = (Number(r.majority_rate_bps) / 100).toFixed(1);
  $('#body').innerHTML = `<div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:22px">
    <div class="card"><h3>Ledger credit</h3><p class="muted">Available to stake, fund rewards or withdraw. ${addrHtml(a)}</p>
      <div class="stat" style="border:0;padding:0 0 14px"><b style="font-size:2.4rem">${fmtGEN(credit, 6)} <small style="font-size:1rem;color:var(--muted)">GEN</small></b><span>Available credit</span></div>
      ${mine ? `<div class="field"><label for="dep">Deposit</label><div style="display:flex;gap:10px"><div class="input-unit" style="flex:1"><input type="text" id="dep" inputmode="decimal" placeholder="0.01"><span>GEN</span></div><button class="btn primary" id="depb">Deposit</button></div></div>
      <button class="btn" id="wd" ${credit > 0n ? '' : 'disabled'} style="width:100%">Withdraw all credit to wallet</button>` : '<p class="muted" style="font-size:.88rem;margin:0">Connect this address to deposit or withdraw.</p>'}</div>
    <div class="card"><h3>Wallet</h3><p class="muted">Native balance on ${CHAIN.name}. Network fees are paid in GEN.</p>
      <div class="stat" style="border:0;padding:0 0 14px"><b style="font-size:2.4rem">${bal === null ? '—' : fmtGEN(bal, 4)} <small style="font-size:1rem;color:var(--muted)">GEN</small></b><span>Wallet balance</span></div>
      ${mine ? '<button class="btn gold" id="faucet" style="width:100%">Get 10 test GEN</button><p class="muted" style="font-size:.82rem;margin:10px 0 0">Studionet is a test network: this asks the Studio node to fund your address. It may be unavailable if the node disables it.</p>' : ''}
      <a class="btn ghost sm" style="margin-top:10px" href="${explorerAddress(a)}" target="_blank" rel="noopener">View on explorer ↗</a></div></div>
    <div class="card"><h3>Track record</h3><p class="muted">Append-only counters kept by the contract for this address.</p><div class="stats" style="margin:0;grid-template-columns:repeat(auto-fit,minmax(140px,1fr))">
      ${stat('Asked', r.questions_asked)}${stat('Resolved', r.questions_resolved)}${stat('Undecided', r.questions_undecided)}${stat('Cancelled', r.questions_cancelled)}
      ${stat('Answers sealed', r.answers_committed)}${stat('Revealed', r.answers_revealed)}${stat('In majority', r.in_majority)}${stat('Outvoted', r.outvoted)}
      ${stat('Excluded', r.excluded)}${stat('Never revealed', r.unrevealed)}${stat('Withdrawn', r.answers_withdrawn)}${stat('Majority rate', rate + '%')}</div>
      <dl class="kv" style="margin-top:18px"><div><dt>Rewards escrowed</dt><dd>${fmtGEN(r.reward_escrowed_wei)} GEN</dd></div><div><dt>Earned as winner</dt><dd style="color:var(--ok)">${fmtGEN(r.earned_wei)} GEN</dd></div><div><dt>Stakes forfeited</dt><dd style="color:var(--err)">${fmtGEN(r.forfeited_wei)} GEN</dd></div></dl></div>
    <div class="card"><h3>Contract ledger</h3><p class="muted">Anyone can audit solvency: the contract’s balance must cover every credit and every locked amount.</p>
      <dl class="kv" style="grid-template-columns:repeat(auto-fit,minmax(150px,1fr))"><div><dt>Solvent</dt><dd>${acc.solvent ? '<span class="badge ok">yes</span>' : '<span class="badge bad">shortfall</span>'}</dd></div><div><dt>Credits</dt><dd>${fmtGEN(acc.credits)} GEN</dd></div><div><dt>Locked rewards</dt><dd>${fmtGEN(acc.rewards)} GEN</dd></div><div><dt>Locked stakes</dt><dd>${fmtGEN(acc.stakes)} GEN</dd></div><div><dt>Liabilities</dt><dd>${fmtGEN(acc.liabilities)} GEN</dd></div><div><dt>Contract balance</dt><dd>${fmtGEN(acc.balance)} GEN</dd></div><div><dt>Unallocated</dt><dd>${fmtGEN(acc.unallocated)} GEN</dd></div></dl></div>`;
  if (!mine) return;
  $('#depb').onclick = async () => {
    const amt = parseGEN($('#dep').value);
    if (!amt || amt <= 0n) return toast('Enter an amount greater than zero.', 'err');
    try { const res = await runTx({ title: 'Deposit credit', intro: `Depositing <b>${fmtGEN(amt, 6)} GEN</b> into your Chorus credit.`, call: (o) => tx.deposit(amt, o) }); if (res.ok) render(); } catch (e) { /* shown in modal */ }
  };
  const wd = $('#wd'); if (wd) wd.onclick = async () => { try { const res = await runTx({ title: 'Withdraw credit', intro: `Sending <b>${fmtGEN(credit, 6)} GEN</b> to your wallet. Withdraw to an externally owned account.`, call: (o) => tx.withdraw(o) }); if (res.ok) render(); } catch (e) { /* shown */ } };
  const fb = $('#faucet'); if (fb) fb.onclick = () => withLoading(fb, async () => { try { await fund(a, 10n * 10n ** 18n); toast('Requested 10 test GEN. It can take a few seconds to arrive.', 'ok'); setTimeout(render, 4000); } catch (e) { toast('The Studio node refused the funding request: ' + esc(e.message), 'err'); } });
}
render();
