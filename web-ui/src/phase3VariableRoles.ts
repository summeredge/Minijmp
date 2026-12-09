import type { Column } from './bridge'

/** Worksheet positions, never column names, are the identity of an assignment. */
export type VariableRoleSpec = {
  id: string
  label: string
  multiple?: boolean
  required?: boolean
  orderMatters?: boolean
  eligible?: (column: Column, index: number) => boolean
  /** Unlisted roles may share columns (e.g. a predictor and its classification). */
  conflicts?: readonly string[]
  hint?: string
}

export type VariableSelections = Readonly<Record<string, readonly number[]>>

export function conflictsFor(role: VariableRoleSpec, roles: readonly VariableRoleSpec[], values: VariableSelections) {
  const conflicts = new Map<number, string>()
  for (const other of roles) {
    if (other.id === role.id || !(role.conflicts?.includes(other.id) || other.conflicts?.includes(role.id))) continue
    for (const index of values[other.id] ?? []) conflicts.set(index, other.label)
  }
  return conflicts
}

export function appendColumns(current: readonly number[], incoming: readonly number[], multiple: boolean): number[] {
  if (!multiple) return incoming.length === 1 ? [incoming[0]] : [...current]
  return [...new Set([...current, ...incoming])]
}
