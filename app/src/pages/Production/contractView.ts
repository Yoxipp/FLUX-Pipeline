// Pure helpers of the contract view of Production (PRODUCT_GOAL step 2): grouping and
// labels over contract values only (lib/contracts.ts), provider agnostic. No React, no fetch.

import { parentParam, refId, splitKey, type Entity, type Task } from '../../lib/contracts'
import type { PipeInfo } from '../../types'

export interface AssetGroup { type: string; entities: Entity[] }      // type = class value ("CHAR"), "" = none
export interface SequenceGroup { key: string; label: string; sequence: Entity | null; shots: Entity[] }

const byName = (a: Entity, b: Entity) => a.ref.name.localeCompare(b.ref.name, undefined, { numeric: true })

/** Assets grouped by class, groups in *compare* order (profile), "" (no class) last. */
export function groupAssets(assets: Entity[], compare: (a: string, b: string) => number): AssetGroup[] {
  const groups = new Map<string, Entity[]>()
  for (const e of assets) {
    const type = e.type ? splitKey(e.type)[1] : ''
    const list = groups.get(type) ?? []
    list.push(e)
    groups.set(type, list)
  }
  return [...groups.entries()]
    .sort(([a], [b]) => (a === '' ? 1 : b === '' ? -1 : compare(a, b)))
    .map(([type, entities]) => ({ type, entities: entities.slice().sort(byName) }))
}

/** Shots under their sequence (whole parent chain, so SQ010 of EP01 and EP02 stay apart).
 *  Sequences without shots are kept; shots whose sequence is not listed get their own group. */
export function groupShots(sequences: Entity[], shots: Entity[]): SequenceGroup[] {
  const groups = new Map<string, SequenceGroup>()
  for (const s of sequences) {
    const chain = parentParam(s.ref)
    groups.set(refId(s.ref), { key: refId(s.ref), label: chain ? `${chain}/${s.ref.name}` : s.ref.name, sequence: s, shots: [] })
  }
  for (const sh of shots) {
    const parent = sh.ref.parent
    const key = parent ? refId(parent) : ''
    let g = groups.get(key)
    if (!g) {
      g = { key, label: parent ? parentParam(sh.ref) : '', sequence: null, shots: [] }
      groups.set(key, g)
    }
    g.shots.push(sh)
  }
  const list = [...groups.values()]
  for (const g of list) g.shots.sort(byName)
  return list.sort((a, b) => (a.key === '' ? 1 : b.key === '' ? -1 : a.label.localeCompare(b.label, undefined, { numeric: true })))
}

/** Bare step values of a task ("step:GEO" -> "GEO"). */
export function taskSteps(task: Task): string[] {
  return task.steps.map(s => splitKey(s)[1]).filter(Boolean)
}

/** Bare status value, "" when the provider has none. */
export function taskStatus(task: Task): string {
  return task.status ? splitKey(task.status)[1] : ''
}

/** Name of the provider serving the entities, as shown in the banner. */
export function providerName(pipe: PipeInfo): string {
  const p = pipe.providers.entities
  return p === 'kitsu' ? 'Kitsu' : p === 'native' ? 'FLUX' : p
}

/** The description attribute, when the provider gives one. */
export function description(entity: Entity): string {
  const d = entity.attributes.description
  return typeof d === 'string' ? d : ''
}
