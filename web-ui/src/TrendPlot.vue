<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { init, use, type EChartsType } from 'echarts/core'
import { LineChart } from 'echarts/charts'
import { DatasetComponent, DataZoomComponent, GridComponent, LegendComponent, TitleComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import type { TrendData } from './bridge'

use([LineChart, DatasetComponent, DataZoomComponent, GridComponent, LegendComponent, TitleComponent,
  TooltipComponent, CanvasRenderer])
const props = defineProps<{ trend: TrendData }>()
const emit = defineEmits<{ sourceRow: [row: number] }>()
const container = ref<HTMLDivElement>()
let chart: EChartsType | undefined
let observer: ResizeObserver | undefined

onMounted(() => {
  const target = container.value!
  chart = init(target)
  chart.on('finished', () => { target.dataset.ready = 'true' })
  const trend = props.trend
  const raw = atob(trend.data)
  const bytes = new Uint8Array(raw.length)
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i)
  const values = new Float64Array(bytes.buffer)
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
    yAxis: trend.axes.map((name, i) => ({ type: 'value', name, nameLocation: 'middle',
      ...(i === 0 ? { min: chartStyle.y_min ?? undefined, max: chartStyle.y_max ?? undefined } : {}),
      nameGap: 40, offset: Math.max(0, i - 1) * axisSpacing, position: i === 0 ? 'left' : 'right',
      scale: true, splitLine: { show: (chartStyle.grid ?? trend.grid) && i === 0 } })),
    series: trend.series.map(({ name, axis }, i) => {
      const per = chartStyle.series_styles?.[name] ?? {}
      const lineStyle = per.line_style ?? chartStyle.line_style
      const width = per.line_width ?? chartStyle.line_width
      const marker = per.marker ?? chartStyle.marker
      return {
        type: 'line', name, yAxisIndex: axis, connectNulls: false,
        showSymbol: marker !== 'none',
        symbol: marker ?? 'circle',
        symbolSize: per.marker_size ?? chartStyle.marker_size ?? 7,
        lineStyle: { ...(lineStyle ? { type: lineStyle } : {}), ...(width ? { width } : {}),
          ...(per.color ?? chartStyle.color ? { color: per.color ?? chartStyle.color } : {}),
          ...(per.opacity ?? chartStyle.opacity ? { opacity: per.opacity ?? chartStyle.opacity } : {}) },
        encode: { x: 'x', y: 'y' + i },
      }
    }),
  })
  if (trend.source_snapshot) {
    chart.on('click', event => {
      if (event.componentType !== 'series') return
      const row = sourceRows[event.dataIndex ?? -1]
      if (row !== undefined) emit('sourceRow', row)
    })
  }
  observer = new ResizeObserver(() => chart?.resize())
  observer.observe(target)
})

onBeforeUnmount(() => { observer?.disconnect(); chart?.dispose() })
defineExpose({ snapshot: () => chart?.getDataURL({ pixelRatio: 1, backgroundColor: '#fff' }).split(',')[1] })
</script>

<template>
  <div class="trend-frame">
    <div ref="container" class="scatter trend-plot" :style="{ minWidth: `${360 + Math.max(0, trend.axes.length - 1) * 62}px` }"
         role="img" :aria-label="trend.title || '时间序列趋势图'"></div>
  </div>
</template>
