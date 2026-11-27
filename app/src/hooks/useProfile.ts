// useProfile.ts - display data of the FLUX keys from GET /profile (bricks milestone 1).
//
// One request per project for the whole session (module cache shared by every component).
// Until it answers, or if it fails, the view is EMPTY_PROFILE: raw token values, neutral
// colors. A failed request is forgotten so the next mount retries. 'flux:refresh' drops
// the cache (a project may have gained a class or a step).

import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { EMPTY_PROFILE, profileView, type ProfileView } from '../lib/profile'

const pending = new Map<string, Promise<ProfileView>>()
const resolved = new Map<string, ProfileView>()
const EVENT = 'flux:profile'

if (typeof window !== 'undefined') {
  window.addEventListener('flux:refresh', () => {
    pending.clear()
    resolved.clear()
    window.dispatchEvent(new Event(EVENT))
  })
}

function loadProfile(key: string): Promise<ProfileView> {
  let p = pending.get(key)
  if (!p) {
    p = api.getProfile(key || undefined)
      .then(r => {
        const view = profileView(r.entries)
        resolved.set(key, view)
        return view
      })
      .catch(() => {
        pending.delete(key)
        return EMPTY_PROFILE
      })
    pending.set(key, p)
  }
  return p
}

/** Profile of *project* (global profile when empty). */
export function useProfile(project?: string | null): ProfileView {
  const key = project || ''
  const [view, setView] = useState<ProfileView>(() => resolved.get(key) ?? EMPTY_PROFILE)

  useEffect(() => {
    let alive = true
    const load = () => {
      const hit = resolved.get(key)
      if (hit) { setView(hit); return }
      loadProfile(key).then(v => { if (alive) setView(v) })
    }
    load()
    window.addEventListener(EVENT, load)
    return () => { alive = false; window.removeEventListener(EVENT, load) }
  }, [key])

  return view
}
