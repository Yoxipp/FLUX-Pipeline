// Pure helpers of the home "Tes tâches" for a project not served by FLUX (contracts only,
// PRODUCT_GOAL step 2). No React, no fetch.

import { splitKey, type Task } from '../../lib/contracts'

/** Assignee names compare case and space insensitive ("Alice Doe" == "alice  doe"). */
const norm = (s: string) => s.trim().toLowerCase().replace(/\s+/g, ' ')

/** Task assigned to *username*. A provider may give full names (Kitsu) where FLUX has a
 *  login: no mapping exists yet (persons contract, PRODUCT_GOAL §4), exact match only. */
export function isMine(task: Task, username: string): boolean {
  const who = norm(username)
  return !!who && task.assignees.some(a => norm(a) === who)
}

/** Open tasks first, then by entity name and task order. "Done" = status DONE / APPROVED. */
export function sortContractTasks(tasks: Task[]): Task[] {
  const done = (t: Task) => ['DONE', 'APPROVED'].includes((t.status ? splitKey(t.status)[1] : '').toUpperCase())
  return tasks.slice().sort((a, b) => Number(done(a)) - Number(done(b))
    || a.entity.name.localeCompare(b.entity.name, undefined, { numeric: true }) || a.order - b.order)
}

/** Map *items* through *fn* with at most *limit* calls in flight; results keep the order. */
export async function mapLimit<T, R>(items: T[], limit: number, fn: (item: T) => Promise<R>): Promise<R[]> {
  const out: R[] = new Array(items.length)
  let next = 0
  const worker = async () => {
    while (next < items.length) {
      const i = next++
      out[i] = await fn(items[i])
    }
  }
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, worker))
  return out
}
