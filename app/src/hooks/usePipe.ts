// usePipe.ts - which provider serves a project (GET /pipe/{project}, pipe.yaml).
//
// One request per project, cached for the session. Until the first answer, `loading` is
// true: Production waits for it before mounting the native view, so useProduction never
// runs on a Kitsu project. 'flux:refresh' re-reads in the background and keeps the previous
// answer meanwhile (a refresh must not unmount the native view and drop its pending save).
// A failed request (old backend, 404) reads as "native", the behavior before pipe.yaml.

import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { PipeInfo } from '../types'

const resolved = new Map<string, PipeInfo | null>()   // null = request failed -> native

export interface PipeState { pipe: PipeInfo | null; loading: boolean; native: boolean }

export function usePipe(project: string | null): PipeState {
  const [state, setState] = useState<PipeState>(() => fromCache(project))

  useEffect(() => {
    let alive = true
    const fetchPipe = () => {
      if (!project) return
      api.getPipe(project)
        .then(p => { resolved.set(project, p) })
        .catch(() => { resolved.set(project, null) })
        .finally(() => { if (alive) setState(fromCache(project)) })
    }
    setState(fromCache(project))
    if (project && !resolved.has(project)) fetchPipe()
    window.addEventListener('flux:refresh', fetchPipe)
    return () => { alive = false; window.removeEventListener('flux:refresh', fetchPipe) }
  }, [project])

  return state
}

function fromCache(project: string | null): PipeState {
  if (!project) return { pipe: null, loading: false, native: true }
  if (!resolved.has(project)) return { pipe: null, loading: true, native: true }
  const pipe = resolved.get(project) ?? null
  return { pipe, loading: false, native: pipe ? pipe.native : true }
}
