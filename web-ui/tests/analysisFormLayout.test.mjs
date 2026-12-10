import assert from 'node:assert/strict'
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

test('a conditional lone half-row and a newly registered field remain usable', () => {
  const groups = groupsFor('histogram', ['bins', 'future_field'])
  assert.equal(groups[0].placement.bins, 'analysis-wide')
  assert.equal(groups[1].placement.future_field, 'analysis-wide')
})
