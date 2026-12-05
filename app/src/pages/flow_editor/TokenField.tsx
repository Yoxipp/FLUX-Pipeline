// TokenField.tsx — Params pane widget of a param with `tokens` (catalogue CatalogPort.tokens,
// e.g. the TokenPath node): a text field (free typing: {shot}, ${var}) plus a menu filled
// with the values of that token section of the current project (GET /folder/projects/{p}/tokens,
// cached per project for the session, ADR 0097 sections). No project selected: plain text field.
// name is narrowed by the type chosen on the same node, shot by its seq.

import { useEffect, useState } from 'react'
import { api, type FluxTokens } from '../../api/client'
import { paramInputStyle } from '../../components/shared/ParamWidget'
import { useTr } from './useTr'

export type ProjectTokens = Partial<FluxTokens>

const cache = new Map<string, Promise<ProjectTokens>>()

function loadTokens(project: string): Promise<ProjectTokens> {
  let p = cache.get(project)
  if (!p) {
    p = api.getTokens(project).then(r => r.tokens ?? {})
    p.catch(() => cache.delete(project))   // a failed load is retried next time
    cache.set(project, p)
  }
  return p
}

export function useProjectTokens(project: string | null | undefined): ProjectTokens | null {
  const [tokens, setTokens] = useState<ProjectTokens | null>(null)
  useEffect(() => {
    setTokens(null)
    if (!project) return
    let ok = true
    loadTokens(project).then(t => { if (ok) setTokens(t) }).catch(() => { if (ok) setTokens(null) })
    return () => { ok = false }
  }, [project])
  return tokens
}

const isExpr = (v: unknown) => typeof v === 'string' && /[{}$]/.test(v)
const given = (v: unknown): v is string => typeof v === 'string' && !!v && !isExpr(v)

// Values of a section (type, name, step, step_shot, task, task_shot, ep, seq, shot), in
// tokens.json order. *scope*: the node's own type (narrows name) or seq (narrows shot).
export function tokenKeys(tokens: ProjectTokens | null, section: string, scope?: unknown): string[] {
  if (!tokens) return []
  switch (section) {
    case 'type': case 'step': case 'step_shot': case 'ep':
      return [...(tokens[section] ?? [])]
    case 'name': {
      const names = Object.entries(tokens.name ?? {})
      return names.filter(([, type]) => !given(scope) || type === scope).map(([n]) => n)
    }
    case 'seq':
      return Object.keys(tokens.seq ?? {})
    case 'shot':
      return Object.keys(tokens.shot ?? {})
        .filter(k => !given(scope) || k.startsWith(`${scope}/`))
        .map(k => k.split('/')[1] ?? k)
    case 'task': case 'task_shot':
      return [...new Set(Object.values(tokens[section] ?? {}).flatMap(t => t.values))]
    default:
      return []
  }
}

export function TokenField({ value, options, onChange, tip, placeholder, section }: {
  value: unknown
  options: string[]            // empty = no project or no key: plain text field
  onChange: (value: string) => void
  tip?: string
  placeholder?: string
  section: string
}) {
  const { tr } = useTr()
  const text = value === null || value === undefined ? '' : String(value)
  return (
    <div style={{ display: 'flex', gap: 4, flex: 1, minWidth: 0 }}>
      <input value={text} title={tip} placeholder={placeholder} onChange={e => onChange(e.target.value)}
             style={{ ...paramInputStyle, fontFamily: 'var(--mono)' }} />
      {options.length > 0 && (
        <select value={options.includes(text) ? text : ''} onChange={e => { if (e.target.value) onChange(e.target.value) }}
                title={tr(`Choisir un token ${section} du projet`, `Pick a ${section} token of the project`)}
                style={{ ...paramInputStyle, flex: '0 0 auto', width: 70, padding: '0 4px', cursor: 'pointer', color: 'var(--ink-3)' }}>
          <option value="">{section}</option>
          {options.map(o => <option key={o} value={o}>{o}</option>)}
        </select>
      )}
    </div>
  )
}
