<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { init, use, type EChartsType } from 'echarts/core'
import { LineChart } from 'echarts/charts'
import { DatasetComponent, DataZoomComponent, GridComponent, LegendComponent, MarkAreaComponent, MarkLineComponent, TitleComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import type { TrendData } from './bridge'
import { plotTarget, type PlotTarget } from './plotRows'
let selection: PlotTarget | undefined

use([LineChart, DatasetComponent, DataZoomComponent, GridComponent, LegendComponent, TitleComponent,
  MarkAreaComponent, MarkLineComponent, TooltipComponent, CanvasRenderer])
const props = defineProps<{ trend: TrendData }>()
const emit = defineEmits<{ sourceRow: [row: number] }>()
const container = ref<HTMLDivElement>()
let chart: EChartsType | undefined
let observer: ResizeObserver | undefined

function vector(encoded: string) {
  const raw = atob(encoded)
  const bytes = new Uint8Array(raw.length)
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i)
  return new Float64Array(bytes.buffer)
}

function guideSeries(trend: TrendData, values: Float64Array) {
  const guides = trend.line_guides
  if (!guides) return []
  const series = []
  for (const [key, item] of Object.entries(guides.averages ?? {})) {
    const i = Number(key)
    const { axis, name } = trend.series[i]
    const means = vector(trend.guide_means![key])
    const data = new Float64Array(2 * trend.count)
    for (let j = 0; j < trend.count; j++) {
      data[2 * j] = values[j * (trend.series.length + 1)]
      data[2 * j + 1] = means[j]
    }
    const color = trend.style?.series_styles?.[name]?.color ?? trend.style?.color ?? trend.guide_colors?.[i]
    series.push({ type: 'line', name: name + ' · MA(' + item.window + ')', yAxisIndex: axis,
      data, dimensions: [{ type: trend.dated ? 'time' : 'float' }, { type: 'float' }], encode: { x: 0, y: 1 },
      color, silent: true, connectNulls: false, symbol: 'emptyCircle', symbolSize: 6,
      lineStyle: { type: 'dashed', width: 2, color } })
  }
  // A separate silent series keeps the reference visible when a measured
  // curve is hidden. Its invisible point contributes to the automatic Y range.
  trend.axes.forEach((_, i) => {
    const axis = trend.axis_ids?.[i] ?? i + 1
    const item = guides.axes?.[axis]
    if (!item) return
    const [target, limit] = trend.reference_colors![axis]
    for (const [field, title] of [['target', '目标'], ['lower', '工艺下限'], ['upper', '工艺上限']] as const) {
      const value = item[field]
      if (value == null) continue
      const color = field === 'target' ? target : limit
      const lineStyle = { color, type: field === 'target' ? 'dashed' : 'dotted', width: 1.5 }
      series.push({ type: 'line', name: 'Y' + axis + ' ' + title + ' ' + value, yAxisIndex: i, color, lineStyle,
        data: [[values[0], value]], showSymbol: false, silent: true, tooltip: { show: false },
        markLine: { silent: true, symbol: 'none', label: { show: false }, lineStyle, data: [{ yAxis: value }] },
        ...(field === 'lower' && item.band ? { markArea: { silent: true, itemStyle: { color: target, opacity: .09 },
          data: [[{ yAxis: value }, { yAxis: item.upper }]] } } : {}) })
    }
  })
  return series
}

onMounted(() => {
  const target = container.value!
  chart = init(target)
  chart.on('finished', () => { target.dataset.ready = 'true' })
  const trend = props.trend
  const values = vector(trend.data)
  const rawRows = atob(trend.source_rows)
  const rowBytes = new Uint8Array(rawRows.length)
  for (let i = 0; i < rawRows.length; i++) rowBytes[i] = rawRows.charCodeAt(i)
  const sourceRows = new Uint32Array(rowBytes.buffer)
  const dimensions = [
    { name: 'x', type: trend.dated ? 'time' : 'float' },
    ...trend.series.map((_, i) => ({ name: `y${i}`, type: 'float' })),
  ]
  const axisSpacing = 62
  const chartStyle = trend.style ?? {}
  chart.setOption({
    animation: false,
    useUTC: true,
    textStyle: { fontFamily: 'Segoe UI, Microsoft YaHei UI, sans-serif' },
    grid: { left: 68, right: 30 + axisSpacing * Math.max(0, trend.axes.length - 1),
      top: ((chartStyle.legend ?? trend.legend) ? 44 : 20) + ((chartStyle.title ?? trend.title) ? 28 : 0),
      bottom: 84, show: chartStyle.grid ?? undefined },
    dataset: { dimensions, source: values },
    title: { text: chartStyle.title ?? trend.title, left: 'center', textStyle: { fontSize: 14 } },
    legend: { show: chartStyle.legend ?? trend.legend, top: (chartStyle.title ?? trend.title) ? 32 : 6, type: 'scroll' },
    tooltip: { trigger: 'axis', renderMode: 'richText' },
    dataZoom: [{ type: 'inside', filterMode: 'none' },
      { type: 'slider', filterMode: 'none', bottom: 8, height: 20 }],
    xAxis: { type: trend.dated ? 'time' : 'value', scale: true, name: chartStyle.xlabel ?? trend.xlabel,
      min: chartStyle.x_min ?? undefined, max: chartStyle.x_max ?? undefined,
      nameLocation: 'middle', nameGap: 30, splitLine: { show: chartStyle.grid ?? trend.grid } },
    yAxis: trend.axes.map((name, i) => ({ type: 'value', nameLocation: 'middle',
      name: trend.line_guides && trend.axes.length > 1 ? 'Y' + (trend.axis_ids?.[i] ?? i + 1) + ' · ' + name : name,
      ...(i === 0 ? { min: chartStyle.y_min ?? undefined, max: chartStyle.y_max ?? undefined } : {}),
      nameGap: 40, offset: Math.max(0, i - 1) * axisSpacing, position: i === 0 ? 'left' : 'right',
      scale: true, splitLine: { show: (chartStyle.grid ?? trend.grid) && i === 0 } })),
    series: [...trend.series.map(({ name, axis }, i) => {
      const per = chartStyle.series_styles?.[name] ?? {}
      const lineStyle = per.line_style ?? chartStyle.line_style
      const width = per.line_width ?? chartStyle.line_width
      const marker = per.marker ?? chartStyle.marker
      return {
        type: 'line', name, yAxisIndex: axis, connectNulls: false,
        ...(trend.line_guides ? { color: per.color ?? chartStyle.color ?? trend.guide_colors?.[i] } : {}),
        showSymbol: marker !== 'none',
        symbol: marker ?? 'circle',
        symbolSize: per.marker_size ?? chartStyle.marker_size ?? 7,
        lineStyle: { ...(lineStyle ? { type: lineStyle } : {}), ...(width ? { width } : {}),
          ...(per.color ?? chartStyle.color ? { color: per.color ?? chartStyle.color } : {}),
          ...(per.opacity ?? chartStyle.opacity ? { opacity: per.opacity ?? chartStyle.opacity } : {}) },
        encode: { x: 'x', y: 'y' + i },
      }
    }), ...guideSeries(trend, values)],
  })
  if (trend.source_snapshot) {
    selection = plotTarget(chart, trend.series.map(({ name, axis }, i) => ({
      name, axis, values, rows: sourceRows, stride: trend.series.length + 1, column: i + 1,
    })))
    chart.on('click', event => {
      if (event.componentType !== 'series' || event.seriesIndex == null || event.seriesIndex >= trend.series.length) return
      const row = sourceRows[event.dataIndex ?? -1]
      if (row !== undefined) emit('sourceRow', row)
    })
  }
  observer = new ResizeObserver(() => chart?.resize())
  observer.observe(target)
})

onBeforeUnmount(() => { observer?.disconnect(); chart?.dispose() })
defineExpose({ plotTarget: () => selection,
  snapshot: () => chart?.getDataURL({ pixelRatio: 1, backgroundColor: '#fff' }).split(',')[1] })
</script>

<template>
  <div class="trend-frame">
    <div ref="container" class="scatter trend-plot" :style="{ minWidth: `${360 + Math.max(0, trend.axes.length - 1) * 62}px` }"
         role="img" :aria-label="trend.title || '时间序列趋势图'"></div>
  </div>
</template>
