import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import test from 'node:test'
import { analysisFormGroups } from '../src/analysisFormLayout.ts'

const field = id => ({ id, label: id, default: null, type: 'number' })
const groupsFor = (name, ids) => analysisFormGroups(name, ids.map(field))
const idsOf = group => group.fields.map(item => item.id)

function fullyGrouped(groups, ids) {
  assert.equal(groups.some(group => !group.title || !group.fields.length), false)
  assert.deepEqual(groups.flatMap(idsOf).sort(), [...ids].sort())
}

test('describe_multiple keeps all exact IDs, including names with spaces', () => {
  const ids = [
    'N', 'Mean', 'SE of Mean', 'Standard Deviation', 'Minimum', 'First Quartile',
    'Median', 'Third Quartile', 'Maximum', 'Variance', 'Coefficient of Variation', 'Sum',
    'Range', 'Interquartile Range', 'Skewness', 'Kurtosis', 'Mode', 'N of Mode',
  ]
  const groups = groupsFor('describe_multiple', ids)
  fullyGrouped(groups, ids)
  assert.ok(groups.some(group => idsOf(group).includes('Variance') && idsOf(group).includes('Standard Deviation')))
})

test('histogram families group every field and lock semantic pairs', () => {
  const common = ['bins', 'binwidth', 'xlabel', 'x_min', 'x_max', 'margin', 'legend', 'grid']
  const grouped = [...common, 'stat', 'multiple', 'element', 'kde', 'kde_only', 'palette']
  const xy = [...common, 'ylabel', 'y_min', 'y_max', 'palette']
  for (const [method, ids] of [
    ['histogram', [...common, 'stat', 'distribution']], ['histogram_grouped', grouped],
    ['histogram_wide', grouped], ['histogram_xy', xy],
  ]) {
    const groups = groupsFor(method, ids)
    fullyGrouped(groups, ids)
    assert.deepEqual(groups.find(group => group.title === '分箱').placement,
      { bins: 'analysis-column-one', binwidth: 'analysis-column-two' })
    assert.ok(groups.some(group => group.placement.x_min === 'analysis-column-one'
      && group.placement.x_max === 'analysis-column-two'))
    if (ids.includes('y_min')) assert.ok(groups.some(group => group.placement.y_min === 'analysis-column-one'
      && group.placement.y_max === 'analysis-column-two'))
    if (ids.includes('kde')) assert.deepEqual(idsOf(groups.find(group => group.title === '密度显示')), ['kde', 'kde_only'])
  }
})

test('count and box place their own settings in the right business groups', () => {
  const common = ['xlabel', 'ylabel', 'y_min', 'y_max', 'references', 'reference_labels', 'legend', 'grid', 'palette']
  const counts = [...common, 'stat']
  const countGroups = groupsFor('count_wide', counts)
  fullyGrouped(countGroups, counts)
  assert.deepEqual(idsOf(countGroups[0]), ['stat'])
  for (const method of ['box_wide', 'box_grouped', 'box_hue']) {
    const ids = [...common, 'swarm', 'swarm_only', 'hide_outliers', 'log_y', 'native_scale', 'whiskers', 'gap']
      .filter(id => method !== 'box_wide' || id !== 'palette')
    if (method !== 'box_wide') ids.push('swarm_size', 'dodge')
    const groups = groupsFor(method, ids)
    fullyGrouped(groups, ids)
    assert.deepEqual(idsOf(groups.find(group => idsOf(group).includes('hide_outliers'))),
      ['whiskers', 'hide_outliers', 'gap'])
    assert.equal(groups.find(group => group.title === '蜂群散点').collapsible, true)
  }
})

test('a missing counterpart and two new fields keep independent standard rows', () => {
  for (const [id, column] of [['bins', 'one'], ['binwidth', 'two']]) {
    const groups = groupsFor('histogram', [id, 'future_field', 'another_field'])
    assert.equal(groups[0].placement[id], 'analysis-column-' + column)
    assert.deepEqual(groups[1].placement, {
      future_field: 'analysis-column-one', another_field: 'analysis-column-one',
    })
    assert.deepEqual(groups[1].rows.map(row => row.fields.map(field => field.id)), [['future_field'], ['another_field']])
  }
})

test('line forms keep reference input immediately before the three display checks', () => {
  const checks = ['reference_labels', 'legend', 'grid']
  const ids = ['xlabel', 'ylabel', 'y_min', 'y_max', 'references', ...checks, 'palette']
  for (const method of ['line', 'line_wide']) {
    const groups = groupsFor(method, [...ids].reverse())
    fullyGrouped(groups, ids)
    assert.deepEqual(idsOf(groups[0]), ids)
    const rows = groups[0].rows
    assert.equal(rows[2].kind, 'standard')
    assert.deepEqual(idsOf(rows[2]), ['references'])
    assert.equal(rows[3].kind, 'checks')
    assert.deepEqual(idsOf(rows[3]), checks)
  }
  const multi = groupsFor('line', ['xlabel', 'references', ...checks, 'palette'])
  assert.deepEqual(idsOf(multi[0]), ['xlabel', 'references', ...checks, 'palette'])
})

test('legacy trend keeps its conditional fields and groups exactly the two decorations', () => {
  const ordinary = ['time_column', 'sample_order', 'mode', 'assignments', 'ylabels', 'title', 'xlabel']
  const decorate = id => ({ ...field(id), type: 'boolean' })
  const build = (skip = []) => analysisFormGroups('time_trend', [
    ...ordinary.map(id => id === 'sample_order' ? decorate(id) : field(id)),
    decorate('legend'), decorate('grid'),
  ].filter(item => !skip.includes(item.id)))[0]
  for (const skip of [[], ['time_column'], ['time_column', 'assignments'], ['grid']]) {
    const group = build(skip)
    assert.deepEqual(group.rows.map(row => row.kind), ['legacy', 'checks'])
    assert.deepEqual(idsOf(group.rows[0]), ordinary.filter(id => !skip.includes(id)))
    assert.deepEqual(idsOf(group.rows[1]), ['legend', 'grid'].filter(id => !skip.includes(id)))
  }
  const unrelated = analysisFormGroups('new_unknown_chart', [decorate('legend'), decorate('grid')])
  assert.equal(unrelated[0].rows[0].kind, 'legacy')
})

function displayRole(field) {
  if (field.type !== 'boolean') return undefined
  if (/^(show_)?legend$/.test(field.id) || /^(显示)?图例$/.test(field.label)) return 'legend'
  if (/^(show_)?grid$/.test(field.id) || /^(显示)?网格线?$/.test(field.label)) return 'grid'
}

test('catalog: field completeness, declared width exceptions and original pair slots', () => {
  const root = fileURLToPath(new URL('../../', import.meta.url))
  const local = fileURLToPath(new URL(process.platform === 'win32'
    ? '../../.venv/Scripts/python.exe' : '../../.venv/bin/python', import.meta.url))
  const python = process.env.MINIJMP_PYTHON ?? (existsSync(local) ? local : 'python')
  const cmd = spawnSync(python, ['-B', '-c',
    "import json,sys; sys.path.insert(0,'code'); from workspace_api import analysis_options; print(json.dumps(analysis_options()))"],
  { cwd: root, encoding: 'utf8', maxBuffer: 4 * 1024 * 1024 })
  assert.equal(cmd.status, 0, cmd.error?.message ?? cmd.stderr)
  const options = JSON.parse(cmd.stdout)
  let registered = 0, fields = 0, legacyRemainder = 0, pairs = 0, reasons = 0
  const displayPairs = [], missingDisplayPairs = [], singleDecoration = [], decorationOnly = []
  for (const option of options) {
    const id = option.id, input = option.parameters ?? []
    const groups = analysisFormGroups(id, input)
    fields += input.length
    const list = groups.flatMap(group => group.fields.map(field => field.id))
    assert.deepEqual(list.toSorted(), input.map(field => field.id).toSorted(), id)
    assert.equal(list.length, new Set(list).size, id)
    assert.deepEqual(groups.flatMap(group => group.rows.flatMap(idsOf)), list, id)
    const legend = input.filter(field => displayRole(field) === 'legend')
    const grid = input.filter(field => displayRole(field) === 'grid')
    if (legend.length && grid.length) {
      assert.equal(legend.length + grid.length, 2, id + ': mark which decorations share a chart')
      const rows = groups.flatMap(group => group.rows).filter(row => row.kind === 'checks')
      if (!rows.some(row => {
        const ids = idsOf(row)
        return ids.includes(legend[0].id) && ids.includes(grid[0].id)
      })) missingDisplayPairs.push(id)
      displayPairs.push(id)
    } else if (legend.length || grid.length) {
      singleDecoration.push(id)
    }
    if (groups.some(group => group.rows.some(row => row.kind !== 'legacy'))) {
      registered++
      if (groups.some(group => group.rows.some(row => row.kind === 'legacy')
        && group.rows.some(row => row.kind === 'checks'))) decorationOnly.push(id)
    }
    else if (input.length) legacyRemainder++
    for (const group of groups) for (const row of group.rows) {
      if (row.kind === 'wide') {
        assert.ok(row.wideReason && row.fields.every(field => group.placement[field.id] === 'analysis-wide'), id)
        reasons++
      }
      if (row.kind === 'checks') assert.ok(row.checkLabel && row.fields.every(field => field.type === 'boolean'), id)
      if (row.kind !== 'standard') continue
      assert.ok(row.fields.every(field => ['analysis-column-one', 'analysis-column-two'].includes(group.placement[field.id])), id)
      if (row.fields.length !== 2) continue
      pairs++
      for (const drop of idsOf(row)) {
        const reduced = analysisFormGroups(id, input.filter(field => field.id !== drop))
        const other = idsOf(row).find(field => field !== drop)
        const target = reduced.find(group => group.fields.some(field => field.id === other))
        assert.equal(target.placement[other], group.placement[other], id + ':' + other)
        assert.deepEqual(idsOf(target.rows.find(row => idsOf(row).includes(other))), [other], id)
      }
    }
  }
  assert.deepEqual(missingDisplayPairs, [],
    'Register the same-chart legend/grid clusters or document why they do not belong together')
  assert.ok(registered > 0 && pairs > 0 && reasons > 0)
  console.log({ methods: options.length, fields, methodsWithSemanticRows: registered,
    legacyWithDecorationCluster: decorationOnly,
    parameterizedLegacyMethods: legacyRemainder, pairsCheckedBothWays: pairs, wideReasons: reasons,
    pairedDisplayMethods: displayPairs, singleDecorationMethods: singleDecoration })
})
