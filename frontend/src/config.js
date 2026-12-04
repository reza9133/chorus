// Central configuration. Override the address at build time with VITE_CHORUS_ADDRESS.
export const CONTRACT_ADDRESS = import.meta.env.VITE_CHORUS_ADDRESS || '0x4478280Eb1f9477c714d17C380b79511D10Ca88b';

export const CHAIN = {
  id: 61999,
  hex: '0xf22f',
  name: 'GenLayer Studionet',
  walletName: 'GenLayer Studio Network',
  rpc: import.meta.env.VITE_GENLAYER_RPC || 'https://studio.genlayer.com/api',
  explorer: 'https://explorer-studio.genlayer.com',
  symbol: 'GEN',
  decimals: 18,
};

export const LINKS = {
  github: 'https://github.com/reza9133/chorus',
  x: 'https://x.com/amirhp771',
  genlayer: 'https://www.genlayer.com',
  genlayerDocs: 'https://docs.genlayer.com',
  explorerContract: `${CHAIN.explorer}/address/${CONTRACT_ADDRESS}`,
};

export const explorerTx = (h) => `${CHAIN.explorer}/tx/${h}`;
export const explorerAddress = (a) => `${CHAIN.explorer}/address/${a}`;

// Mirrors the contract constants (contracts/chorus.py v1.0.0)
export const LIMITS = {
  minRewardWei: 10n ** 14n, minStakeWei: 10n ** 14n,
  maxId: 64, minQuestion: 10, maxQuestion: 400, maxAnswer: 240,
  minReporters: 3, maxReporters: 12,
  minWindow: 120, maxCommitHorizon: 30 * 86400, maxRevealWindow: 7 * 86400, adjudicationWindow: 3 * 86400,
  maxAdjudicationCalls: 6, maxAssessments: 3, retryCooldown: 60,
};
