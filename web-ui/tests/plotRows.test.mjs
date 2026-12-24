import assert from 'node:assert/strict'
import test from 'node:test'
import { mergeRows, plotTarget } from '../src/plotRows.ts'

const dom = {}
function makeChart(selected, dualAxis = false) {
  return {
    getDom: () => dom,
    getWidth: () => 100,
    getHeight: () => 100,
    getOption: () => ({ grid: [{ left: 10, top: 10, right: 10, bottom: 10 }], legend: [{ selected }] }),
    convertFromPixel: (axes, [x, y]) => dualAxis && axes.yAxisIndex === 1 ? [x, 200 - y] : [x, 100 - y],
  }
}

const series = [
  { name: 'A', values: new Float64Array([20, 80, 30, 80]), rows: new Uint32Array([1, 2]) },
  { name: 'B', values: new Float64Array([20, 80, 40, 80]), rows: new Uint32Array([2, 3]) },
]

test('plotTarget skips hidden legend entries and deduplicates overlapping groups', () => {
  assert.deepEqual(plotTarget(makeChart({ A: false, B: true }), series).rows([0, 0, 1, 1]), [2, 3])
  assert.deepEqual(plotTarget(makeChart({ A: false, B: false }), series).rows([0, 0, 1, 1]), [])
  assert.deepEqual(plotTarget(makeChart({}), series).rows([0, 0, 1, 1]), [1, 2, 3])
})

test('plotTarget maps multi-axis series with raw stride and column offsets', () => {
  const multi = [
    { name: 'left', values: new Float64Array([20, 80, 0, 30, 80, 0, 40, 80, 0]), rows: new Uint32Array([10, 11, 12]), axis: 0, stride: 3, column: 1 },
    { name: 'right', values: new Float64Array([20, 0, 120, 30, 0, 130, 40, 0, 140]), rows: new Uint32Array([20, 21, 22]), axis: 1, stride: 3, column: 2 },
  ]
  assert.deepEqual(plotTarget(makeChart({}, true), multi).rows([0, 0, 1, 1]), [10, 11, 12, 20, 21, 22])
})

test('plotTarget returns no rows outside the plotting grid', () => {
  assert.deepEqual(plotTarget(makeChart({}), series).rows([0, 0, 0.05, 0.05]), [])
})

test('mergeRows replaces on a new selection and appends deduplicated rows with Ctrl', () => {
  assert.deepEqual(mergeRows(undefined, [4, 5], false), [4, 5])
  assert.deepEqual(mergeRows([4, 5], [2, 3], false), [2, 3])
  assert.deepEqual(mergeRows([4, 5], [2, 3], true), [4, 5, 2, 3])
  assert.deepEqual(mergeRows([4, 5, 2], [2, 3, 4], true), [4, 5, 2, 3])
})
