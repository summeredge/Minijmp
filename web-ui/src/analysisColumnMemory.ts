import type { Column } from './bridge'

// Variable bindings from a successful run, not parameter drafts or worksheet positions.
export type ColumnBinding = { column: Column; role: 'first' | 'variable' | 'factor' }

export function bindColumns(schema: Column[], first: number | undefined, variables: number[], categorical: number[]): ColumnBinding[] {
  const bindings: ColumnBinding[] = []
  if (first !== undefined && schema[first]) bindings.push({ column: schema[first], role: 'first' })
  for (const i of variables) if (schema[i]) bindings.push({ column: schema[i], role: 'variable' })
  // Category order is independent of predictor order; never reinterpret Y or unselected columns as factors.
  for (const i of categorical) if (schema[i] && variables.includes(i)) bindings.push({ column: schema[i], role: 'factor' })
  const position = columnResolver(schema)
  return bindings.filter(binding => position(binding) >= 0)
}

export function columnResolver(schema: Column[]) {
  const positions = new Map<string, number>()
  schema.forEach(({ name }, i) => positions.set(name, positions.has(name) ? -1 : i))
  return (binding: ColumnBinding, numericOnly = false) => {
    const i = positions.get(binding.column.name) ?? -1
    return i >= 0 && (numericOnly ? realNumericColumn(schema[i]) : schema[i].dtype === binding.column.dtype) ? i : -1
  }
}

export function realNumericColumn(column: Column) {
  return /^(?:u?int\d+|float\d+|double|decimal\d+)(?:\[|$)/i.test(column.dtype)
}
