import type { EChartsType } from 'echarts/core'

export type PlotTarget = { element: HTMLElement; rows: (bounds: number[]) => number[] }

export function mergeRows(selected: number[] | undefined, hits: number[], append: boolean): number[] {
  return append && selected ? [...new Set([...selected, ...hits])] : hits
}

// Use raw observations, including overlapping points in large-mode scatter plots.
export function plotTarget(chart: EChartsType, series: {
  values: Float64Array; rows: Uint32Array; name?: string; axis?: number; stride?: number; column?: number
}[]): PlotTarget {
  return { element: chart.getDom(), rows([left, top, right, bottom]) {
    const selected = new Set<number>()
    const option = chart.getOption() as {
      legend?: { selected?: Record<string, boolean> }[]
      grid: { left: number; top: number; right: number; bottom: number }[]
    }
    const grid = option.grid[0]
    const width = chart.getWidth(), height = chart.getHeight()
    const x1 = Math.max(grid.left, left * width), x2 = Math.min(width - grid.right, right * width)
    const y1 = Math.max(grid.top, top * height), y2 = Math.min(height - grid.bottom, bottom * height)
    if (x1 > x2 || y1 > y2) return []
    for (const { values, rows, name, axis = 0, stride = 2, column = 1 } of series) {
      if (name && option.legend?.[0].selected?.[name] === false) continue
      const axes = { xAxisIndex: 0, yAxisIndex: axis }
      const [xmin, ymax] = chart.convertFromPixel(axes, [x1, y1]) as number[]
      const [xmax, ymin] = chart.convertFromPixel(axes, [x2, y2]) as number[]
      for (let i = 0; i < rows.length; i++) {
        const x = values[i * stride], y = values[i * stride + column]
        if (x >= xmin && x <= xmax && y >= ymin && y <= ymax) selected.add(rows[i])
      }
    }
    return [...selected]
  } }
}
