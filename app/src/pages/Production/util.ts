// Shared helpers for the Production Tab.

// Asset types created from Production, in this order (2026-11-06, values ADR 0097).
// fxrig is animated: its assets show under char and are no longer created from here.
// A creation rule, not display data: labels and colors come from GET /profile (useProfile).
export const TYPE_ORDER = ['char', 'env', 'props'] as const
export type AssetType = (typeof TYPE_ORDER)[number]

// Deterministic hue from a task label — cheap, no dependency, no lookup table.
export const taskColorFromName = (name: string): string => {
  let h = 0
  for (let i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) & 0xffff
  return `oklch(66% 0.06 ${h % 360})`
}

// Deterministic hue for a sequence — spread across the wheel using an
// approximation of the golden angle so consecutive seqs land in different
// zones of the color spectrum.
function hueFromKey(key: string): number {
  let h = 0
  for (let i = 0; i < key.length; i++) h = (h * 31 + key.charCodeAt(i)) & 0xffff
  return (h * 137) % 360
}

function hslToHex(h: number, s: number, l: number): string {
  // s, l in [0, 100]; h in [0, 360). Returns "#rrggbb".
  const S = s / 100, L = l / 100
  const C = (1 - Math.abs(2 * L - 1)) * S
  const X = C * (1 - Math.abs(((h / 60) % 2) - 1))
  const m = L - C / 2
  let r = 0, g = 0, b = 0
  if (h < 60)       { r = C; g = X; b = 0 }
  else if (h < 120) { r = X; g = C; b = 0 }
  else if (h < 180) { r = 0; g = C; b = X }
  else if (h < 240) { r = 0; g = X; b = C }
  else if (h < 300) { r = X; g = 0; b = C }
  else              { r = C; g = 0; b = X }
  const toHex = (n: number) => Math.round((n + m) * 255).toString(16).padStart(2, '0')
  return `#${toHex(r)}${toHex(g)}${toHex(b)}`
}

// Default seq color as hex — same shape used by <input type="color">.
export const defaultSeqColor = (key: string): string =>
  hslToHex(hueFromKey(key), 55, 58)

// Given a seq's effective color, return a related (darker/desaturated) shade
// for its shots — same hue family, lower lightness.
export const shotColorFromSeqColor = (seqColor: string): string =>
  `color-mix(in oklch, ${seqColor} 78%, black 22%)`

// $FLUX/... → absolute (mirror of ActivityPanel.tsx's expandFluxPath).
export function expandFluxPath(stored: string, workspace: string | null | undefined): string {
  if (!stored) return stored
  if (stored.startsWith('$FLUX/')) return workspace ? `${workspace}/${stored.slice('$FLUX/'.length)}` : stored
  if (stored === '$FLUX') return workspace ?? stored
  return stored
}
