import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { stripTypeScriptTypes } from 'node:module'
import { runInNewContext } from 'node:vm'
import test from 'node:test'

// Run the shipping Vue functions with a fake bridge; never contact a PI installation.
const dialogs = readFileSync(new URL('../web-ui/src/PiImportDialogs.vue', import.meta.url), 'utf8')
const names = ['normalizePiTags', 'estimatePiPoints', 'importPi']
const functions = names.map(name => {
  const match = dialogs.match(new RegExp('^(?:async )?function ' + name + '\\([^]*?^}', 'm'))
  assert.ok(match, name)
  return stripTypeScriptTypes(match[0])
}).join('\n')

function runProbe({ rule = '45s', end = '*', start = '*-90s', confirm = false } = {}) {
  const box = value => ({ value })
  const calls = []
  const prompts = []
  const context = {
    props: { busy: false }, piBusy: box(false), piRequestId: 0, piImportSession: 1,
    activePiImportId: null, piCommitting: box(false), activePiPath: () => 'mock-config',
    piConnectionDirty: () => false, tags: box('A,B'), start: box(start), end: box(end),
    interval: box('custom'), customPiInterval: box(rule), tagStatus: box(''),
    window: { confirm: message => { prompts.push(message); return confirm } },
    desktop: async () => ({ read_pi: async (...args) => { calls.push(args); return false } })
  }
  const result = runInNewContext(functions + '\n;({importPi, estimatePiPoints})', context)
  return { context, calls, prompts, ...result }
}

test('one-minute default; inclusive 45-second grid for two tags; rejects zero', () => {
  assert.match(dialogs, /const interval = ref\('1m'\)/)
  const { estimatePiPoints } = runProbe()
  assert.equal(estimatePiPoints(['A','B'], '*-90s', '*', '45s'), 6)
  assert.throws(() => estimatePiPoints(['A'], '*-90s', '*', '0s'), /正整数/)
})

test('a rejected large or unestimable request never reaches the PI bridge', async () => {
  for (const start of ['2000-01-01T00:00:00Z', '*-1w']) {
    const { importPi, context, prompts, calls } = runProbe({ start, rule: '1s' })
    await importPi()
    assert.equal(prompts.length, 1)
    assert.equal(calls.length, 0)
    assert.equal(context.piBusy.value, false)
  }
})
test('valid custom interval reaches the bridge without an unnecessary prompt', async () => {
  const { importPi, prompts, calls } = runProbe()
  await importPi()
  assert.equal(prompts.length, 0)
  assert.equal(calls.length, 1)
  assert.equal(calls[0][4], '45s')
})
