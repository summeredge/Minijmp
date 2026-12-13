import type { LineAxes, LineAxisMode, LineAxisOptions, LineGuides } from './bridge'

export const defaultLineAxes = (): LineAxes => ({ mode: 'single', assignments: {}, axes: {} })
export const lineAxisLimit = (mode: LineAxisMode, seriesCount: number) =>
  mode === 'single' ? 1 : mode === 'dual' ? 2 : Math.max(2, seriesCount)

export function assignedLineAxis(config: LineAxes, key: string, index: number, total: number) {
  if (config.mode === 'single') return 1
  const max = lineAxisLimit(config.mode, total)
  const fallback = config.mode === 'dual' ? (index === 1 ? 2 : 1) : Math.min(index + 1, max)
  const previous = config.assignments[key]
  return previous >= 1 && previous <= max ? previous : fallback
}

export function selectedLineAxes(config: LineAxes, names: Record<string, string>, logy = false): LineAxes {
  const keys = Object.keys(names)
  const assignments = Object.fromEntries(keys.map((key, index) =>
    [key, assignedLineAxis(config, key, index, keys.length)]))
  const axes: Record<string, LineAxisOptions> = {}
  for (const axis of [...new Set(Object.values(assignments))].sort((a, b) => a - b)) {
    const { title = '', unit = '', min, max, step } = config.axes[axis] ?? {}
    const numeric = (value: number | null | undefined) => Number.isFinite(value) ? value as number : null
    axes[axis] = { title, unit, min: numeric(min), max: numeric(max), step: logy ? null : numeric(step) }
  }
  return { mode: config.mode, assignments, axes }
}

// Keep unused Y settings in the dialog draft when toggling modes. Only the
// physical axes in this preview/result participate, never their display offsets.
export function selectedGuides(guides: LineGuides, ids?: number[]): LineGuides {
  const axes = Object.fromEntries(Object.entries(guides.axes ?? {}).filter(([key]) => !ids || ids.includes(+key)))
  const averages = guides.averages ?? {}
  return Object.keys(axes).length || Object.keys(averages).length ? { axes, averages } : {}
}

export function lineAxesError(config: LineAxes, names: Record<string, string>, logy = false) {
  const snapshot = selectedLineAxes(config, names, logy)
  if (config.mode !== 'single' && Object.keys(snapshot.axes).length < 2)
    return '请选择至少两个 Y 变量，并分配到不同的纵轴。'
  for (const [axis, { min, max, step }] of Object.entries(snapshot.axes)) {
    if (min != null && max != null && min >= max) return `Y${axis} 下限须小于上限。`
    if (step != null && (step <= 0 || logy)) return `Y${axis} 刻度间隔须为正，仅适用于线性轴。`
    if (logy && (min != null && min <= 0 || max != null && max <= 0)) return `Y${axis} 对数轴的范围须为正。`
    if (step != null && min != null && max != null && (max - min) / step > 200)
      return `Y${axis} 刻度过密，请增大间隔或缩小范围。`
  }
  return ''
}
