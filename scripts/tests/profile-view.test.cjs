const { test } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const ts = require('typescript')

const mod = { exports: {} }
const js = ts.transpileModule(fs.readFileSync('app/src/lib/profile.ts', 'utf8'), { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText
new Function('exports', 'module', 'require', js)(mod.exports, mod, () => ({}))
const { profileView, EMPTY_PROFILE, FALLBACK_COLOR, UNKNOWN_ORDER } = mod.exports

const entry = (key, label, extra = {}) => {
  const [domain, value] = key.split(':')
  return { key, domain, value, label, plural: '', icon: '', color: '', order: 0, ...extra }
}
const profile = profileView([
  entry('class:CHAR', 'Chara', { color: 'var(--prod-chara)', order: 0 }),
  entry('class:FXRIG', 'FX Rig', { plural: 'FX Rigs', color: 'var(--prod-fx)', order: 3 }),
  entry('class:SET', 'Set', { order: 4 }),
  entry('status:WIP', 'En cours'),
  entry('entity:shot', 'Shot', { plural: 'Shots' }),
])

test('labels, plurals and colors come from the entries', () => {
  assert.equal(profile.label('status', 'WIP'), 'En cours')
  assert.equal(profile.plural('class', 'FXRIG'), 'FX Rigs')
  assert.equal(profile.plural('class', 'CHAR'), 'Chara')   // no plural: label
  assert.equal(profile.color('class', 'CHAR'), 'var(--prod-chara)')
  assert.equal(profile.color('class', 'SET'), FALLBACK_COLOR)   // empty color: fallback
})
test('token domains match case insensitively, entity kinds are lower case', () => {
  assert.equal(profile.label('class', 'fxrig'), 'FX Rig')
  assert.equal(profile.plural('entity', 'SHOT'), 'Shots')
})
test('unknown keys show their value, sort last, then by value', () => {
  assert.equal(profile.label('class', 'VEHICLE'), 'VEHICLE')
  assert.equal(profile.order('class', 'VEHICLE'), UNKNOWN_ORDER)
  assert.deepEqual(['VEHICLE', 'SET', 'BOAT', 'CHAR'].sort(profile.compare('class')), ['CHAR', 'SET', 'BOAT', 'VEHICLE'])
})
test('the empty profile is the fallback', () => {
  assert.equal(EMPTY_PROFILE.loaded, false)
  assert.equal(profile.loaded, true)
  assert.equal(EMPTY_PROFILE.label('status', 'WIP'), 'WIP')
  assert.equal(EMPTY_PROFILE.color('class', 'CHAR'), FALLBACK_COLOR)
})
