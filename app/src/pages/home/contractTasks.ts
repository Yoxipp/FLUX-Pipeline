// Pure helpers of the home "Tes tâches" for a project not served by FLUX (contracts only,
// PRODUCT_GOAL step 2). No React, no fetch.

import { splitKey, type Task } from '../../lib/contracts'

/** Open tasks first, then by entity name and task order. "Done" = status DONE / APPROVED. */
export function sortContractTasks(tasks: Task[]): Task[] {
  const done = (t: Task) => ['DONE', 'APPROVED'].includes((t.status ? splitKey(t.status)[1] : '').toUpperCase())
  return tasks.slice().sort((a, b) => Number(done(a)) - Number(done(b))
    || a.entity.name.localeCompare(b.entity.name, undefined, { numeric: true }) || a.order - b.order)
}
