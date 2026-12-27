import assert from 'node:assert/strict'
import test from 'node:test'
import { bindColumns, columnResolver } from '../src/analysisColumnMemory.ts'

const c = (name, dtype = 'float64') => ({ name, dtype })
const schema = [c('温度'), c('流量'), c('班组', 'str'), c('负荷')]

test('OLS keeps response, ordered X variables and the categorical subset by name after reordering', () => {
  const saved = bindColumns(schema, 0, [3, 2, 1], [2, 3, 0])
  const position = columnResolver([schema[2], schema[1], schema[3], schema[0]])
  assert.deepEqual(saved.map(b => [b.role, position(b)]),
    [['first', 3], ['variable', 2], ['variable', 0], ['variable', 1], ['factor', 0], ['factor', 2]])
})

test('multiple describe neither invents a response nor silently binds removed or retyped columns', () => {
  const saved = bindColumns(schema, undefined, [3, 0, 1], [])
  const position = columnResolver([c('X'), c('流量', 'str'), schema[3]])
  assert.deepEqual(saved.map(b => [b.role, position(b)]), [['variable', 2], ['variable', -1], ['variable', -1]])
})

test('ambiguous names cannot be captured or restored; a same-position replacement is not the original', () => {
  const ambiguous = [schema[0], schema[0], schema[2]]
  assert.deepEqual(bindColumns(ambiguous, 0, [1, 2], []).map(b => b.column.name), ['班组'])
  const [saved] = bindColumns(schema, 0, [], [])
  assert.equal(columnResolver(ambiguous)(saved), -1)
  assert.equal(columnResolver([c('其它')])(saved), -1)
})

test('existing single-numeric memory accepts an int-to-float conversion, never text', () => {
  const [saved] = bindColumns([c('X', 'int64')], 0, [], [])
  assert.equal(columnResolver([c('X')])(saved, true), 0)
  assert.equal(columnResolver([c('X', 'str')])(saved, true), -1)
})
