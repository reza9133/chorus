# Chorus frontend

A multi-page, build-light frontend for **Chorus**, the semantic Schelling-point oracle on GenLayer.
It talks directly to the deployed contract on **GenLayer Studionet**; there is no backend.

| | |
| --- | --- |
| Live app | <https://chorus-b3m.pages.dev/> |
| Contract | `0x4478280Eb1f9477c714d17C380b79511D10Ca88b` ([explorer](https://explorer-studio.genlayer.com/address/0x4478280Eb1f9477c714d17C380b79511D10Ca88b)) |
| Network | GenLayer Studionet, chain ID `61999` (`0xf22f`), RPC `https://studio.genlayer.com/api` |
| Stack | Vite (multi-page) · vanilla ES modules · `genlayer-js` ^2.2 · self-hosted fonts |
| Wallets | **EIP-6963** discovery, EIP-1193 session, working connect / disconnect / switch-network |

## Pages

| Page | File | What it does |
| --- | --- | --- |
| Home | `index.html` | Hero animation, live stats, how it works, latest questions, video demo, integration snippet |
| Explore | `explore.html` | Paged, filterable list of every question (`list_questions`) |
| Question | `question.html?asker=0x…&id=…` | Timeline, details, validator groups, reporters table, role-aware actions: commit, withdraw, reveal, adjudicate, close, cancel |
| Ask | `ask.html` | Open a question: validation, automatic credit deposit, suitability-gate progress |
| My answers | `vault.html` | Local vault of sealed answers and salts; export / import backup |
| Account | `account.html` | Ledger credit (deposit / withdraw), wallet balance, test-GEN faucet, track record, solvency |
| Oracle | `oracle.html` | `get_ruling` lookup with `genlayer-js` / contract snippets |
| Docs | `docs.html`, `api.html`, `security.html` | Guide, full contract API, design & threat model |
| Demo | `demo.html` | Video walkthrough with chapters |

## Run

```bash
npm install
npm run dev        # http://localhost:5173
npm run build      # static site in dist/
npm run preview
```

Needs Node 18+. Open the site over **HTTPS or localhost** (the answer commitment uses `crypto.subtle`).

### Configuration

Everything lives in `src/config.js`. Override at build time:

```bash
VITE_CHORUS_ADDRESS=0x…  npm run build     # another deployment of the contract
VITE_GENLAYER_RPC=https://…  npm run build # another RPC endpoint
```

### Deploy to Cloudflare Pages

1. Dashboard → **Workers & Pages** → **Create** → **Pages** → **Connect to Git** → pick the `chorus` repository
   (if the form asks for a *Deploy command*, you are in the Workers flow: go back and choose **Pages**).
2. Settings:

   | Field | Value |
   | --- | --- |
   | Production branch | `main` |
   | Framework preset | `Vite` (or `None`) |
   | Root directory (advanced) | `frontend` |
   | Build command | `npm run build` |
   | Build output directory | `dist` |
   | Environment variable | `NODE_VERSION` = `22` (Vite 7 needs Node 20.19+ / 22.12+) |

3. **Save and Deploy**. Every `git push` redeploys; pages are plain HTML so no redirect rules are needed.

No build step? Use **Create → Pages → Upload assets** and upload the contents of a ready `dist/` folder.
Any other static host works too. `public/_headers` sets caching and security headers on Cloudflare Pages / Netlify;
`vite.config.js` picks up every `*.html` in the project root automatically and links are relative, so the site also works
under a sub-path (for example GitHub Pages).

## How the wallet layer works (`src/wallet.js`)

* On load the page dispatches `eip6963:requestProvider` and collects every `eip6963:announceProvider`; the connect modal
  lists them. If no wallet announces itself, a legacy `window.ethereum` entry is offered as a fallback.
* **Connect** calls `eth_requestAccounts` on the chosen provider and remembers its `rdns` to reconnect silently (`eth_accounts`).
* **Disconnect** removes all listeners, clears the stored session and calls `wallet_revokePermissions` (EIP-2255) so the wallet
  forgets the site as well.
* **Wrong network** shows a banner and a header pill. *Switch to Studionet* calls `wallet_switchEthereumChain` and, when the
  wallet does not know chain `61999`, `wallet_addEthereumChain` with the Studionet RPC, GEN currency and explorer.
* Every write checks connection and network first, then runs through `runTx` (animated progress modal).

## How writes work (`src/chain.js`)

Studio v0.123 / Consensus v0.6 needs explicit fees, so each write does:

1. `estimateTransactionFeesForWrite()` (falls back to `estimateTransactionFees()`),
2. `writeContract({ …, fees })` signed by the user's wallet,
3. `waitForTransactionReceipt({ status: ACCEPTED })`,
4. reads the **leader receipt**: a transaction can be accepted by consensus and still have `execution_result = ERROR`;
   the `[EXPECTED] …` reason is extracted and shown in plain text, and `UNDETERMINED` is reported as retryable.

Reads go through one serialized, cached queue (Studionet allows about 60 requests per minute per IP) with automatic retry.

## Secrets

The reveal needs the answer and its salt. The site generates a 256-bit salt, builds the SHA-256 commitment locally
(`src/commit.js`, byte-for-byte compatible with `scripts/chorus_tools.py`), keeps `{answer, salt}` in `localStorage`
(`src/vault.js`) and offers a backup download right after sealing. It also refuses to send a reveal whose recomputed
commitment does not match the one on chain.

## Demo video player (`src/player.js`)

Seeking (chapters and the progress bar) needs a host that answers HTTP `Range` requests. If a host or proxy does not, browsers
restart the video at 0:00. The player therefore probes for `206 Partial Content`; when it is missing (or seeking visibly fails)
it downloads the file once into a Blob URL, which is always seekable, and keeps playing from there. The MP4 has a keyframe every
4 s and exactly at each chapter start, `+faststart`, and is about 7.7 MB.

## Tests and the demo video

```bash
# real chain layer (genlayer-js) against a fake local RPC, with a simulated EIP-6963 wallet
python3 tools/test/real-path.py

# video chapters and scrubbing, with and without HTTP Range support (needs `npm run build` first)
python3 tools/test/player.py

# video demo: simulated Studionet + simulated wallet (never shipped with the site)
npm run build:demo
python3 tools/demo/record.py 1 && python3 tools/demo/record.py 2 && python3 tools/demo/record.py 3
python3 tools/demo/record.py merge        # writes public/media/chorus-demo.mp4, poster and chapters.json
```

`vite build --mode demo` swaps `src/chain.js` for `src/demo/mockchain.js`, a scripted stand-in for the contract
(same view shapes and rules), so the whole lifecycle can be recorded in minutes without spending test GEN.
The video is therefore a **simulated** walkthrough of the real UI; it says so on screen and on the demo page.
Re-record it against the live network by running the same steps by hand and replacing `public/media/chorus-demo.mp4`
(update the chapter times in `src/chapters.js`).

## Brand

* `public/logo.svg`, `public/favicon.svg`, `public/brand/chorus-*.svg`: the Chorus mark (a "C" of concentric arcs, the voices,
  with a gold focal point, the Schelling point).
* `public/brand/genlayer-*.svg`, `gen-token.svg`: from the official GenLayer media kit.
* Palette: paper `#FBFAF6`, ink `#14161F`, GenLayer cobalt `#1311F0`, gold `#A9822F`. Type: Source Serif 4, Inter, JetBrains Mono.

## Links

[GitHub](https://github.com/reza9133/chorus) · [X @amirhp771](https://x.com/amirhp771) · [Explorer](https://explorer-studio.genlayer.com/address/0x4478280Eb1f9477c714d17C380b79511D10Ca88b)
