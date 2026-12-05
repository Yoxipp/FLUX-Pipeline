// Display data of the FLUX keys (entity kinds, asset types, steps, statuses), served by
// GET /profile (bricks milestone 1, ADR 0096). Pure module, no React, no fetch: the hook
// lives in hooks/useProfile.ts. A key the profile does not know shows its own value, a
// neutral color and sorts after the known keys, by value.

export interface ProfileEntry {
  key: string      // "domain:value", e.g. "type:char"
  domain: string   // entity | type | step | status
  value: string
  label: string
  plural: string
  icon: string
  color: string    // CSS color or var(); "" = none
  order: number
}

export interface ProfileResponse {
  project: string | null
  entries: ProfileEntry[]
}

export interface ProfileView {
  /** True once entries came from the backend (false = fallback, every key unknown). */
  loaded: boolean
  entry: (domain: string, value: string) => ProfileEntry | undefined
  label: (domain: string, value: string) => string
  plural: (domain: string, value: string) => string
  color: (domain: string, value: string, fallback?: string) => string
  order: (domain: string, value: string) => number
  /** Sort comparator on values of one domain: profile order, then value. */
  compare: (domain: string) => (a: string, b: string) => number
}

export const FALLBACK_COLOR = 'var(--ink-3)'
export const UNKNOWN_ORDER = 1000

// Each domain keeps its own norm (ADR 0097): statuses are upper-case codes (status:WIP),
// entity kinds are lower case, token values (type:char, step:setDress) are used as
// written (lowercase, camelCase when several words: never case-folded).
const normalize = (domain: string, value: string): string =>
  domain === 'status' ? value.toUpperCase() : domain === 'entity' ? value.toLowerCase() : value

export function profileView(entries: ProfileEntry[] | null | undefined): ProfileView {
  const byKey = new Map<string, ProfileEntry>()
  for (const e of entries ?? []) byKey.set(e.key, e)
  const entry = (domain: string, value: string) => byKey.get(`${domain}:${normalize(domain, value)}`)
  const order = (domain: string, value: string) => entry(domain, value)?.order ?? UNKNOWN_ORDER
  return {
    loaded: entries != null,
    entry,
    label: (domain, value) => entry(domain, value)?.label || value,
    plural: (domain, value) => {
      const e = entry(domain, value)
      return e?.plural || e?.label || value
    },
    color: (domain, value, fallback = FALLBACK_COLOR) => entry(domain, value)?.color || fallback,
    order,
    compare: domain => (a, b) => order(domain, a) - order(domain, b) || a.localeCompare(b),
  }
}

/** Used before /profile answers, or when it fails. */
export const EMPTY_PROFILE: ProfileView = profileView(null)
