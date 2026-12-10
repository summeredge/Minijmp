<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { init, use, type EChartsType } from 'echarts/core'
import { ScatterChart } from 'echarts/charts'
import { GridComponent, DataZoomComponent, TooltipComponent, BrushComponent, ToolboxComponent, LegendComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import type { ChartData } from './bridge'

use([ScatterChart, GridComponent, DataZoomComponent, TooltipComponent, BrushComponent, ToolboxComponent, LegendComponent, CanvasRenderer])
const props = defineProps<{ data: ChartData; selectable?: boolean }>()
const emit = defineEmits<{ point: [index: number]; region: [bounds: number[]]; sourceRow: [row: number] }>()
const container = ref<HTMLDivElement | null>(null)
let chart: EChartsType | null = null
let observer: ResizeObserver | null = null
function decode(encoded: string) {
  const raw = atob(encoded)
  const bytes = new Uint8Array(raw.length)
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i)
  return bytes.buffer
}
onMounted(() => {
  chart = init(container.value!)
  chart.on('finished', () => container.value?.setAttribute('data-ready', 'true'))
  const { points: encoded, count, x_label, y_label, groups } = props.data
  const refs = []
  if (typeof props.data.x_ref === 'number') refs.push({ xAxis: props.data.x_ref })
  if (typeof props.data.y_ref === 'number') refs.push({ yAxis: props.data.y_ref })
  const markLine = refs.length ? {
    markLine: { silent: true, symbol: 'none', lineStyle: { color: '#7a8f8b', type: 'dashed' }, data: refs },
  } : {}
  const sourceRows = groups?.map(group => new Uint32Array(decode(group.rows)))
  const singlePoints = groups ? undefined : new Float64Array(decode(encoded ?? ''))
  const singleRows = !groups && props.data.source_rows ? new Uint32Array(decode(props.data.source_rows)) : undefined
  const style = props.data.style ?? {}
  const series = groups
    ? groups.map((group, index) => {
        const per = style.series_styles?.[group.label] ?? {}
        return {
        type: 'scatter', name: group.label, dimensions: ['X', 'Y'], data: new Float64Array(decode(group.points)),
        symbol: per.marker ?? style.marker ?? 'circle',
        symbolSize: per.marker_size ?? style.marker_size ?? (count >= 5000 ? 4 : 8),
        itemStyle: { ...(per.color ?? style.color ? { color: per.color ?? style.color } : {}),
          opacity: per.opacity ?? style.opacity ?? 0.72 },
        ...(index === 0 ? markLine : {}),
        }
      })
    : [{
        type: 'scatter', dimensions: ['X', 'Y'], data: singlePoints,
        symbol: style.marker ?? 'circle',
        large: !props.selectable && count >= 5000, progressive: 25_000,
        symbolSize: style.marker_size ?? (count >= 5000 ? 3 : 7),
        itemStyle: { color: style.color ?? '#087f74', opacity: style.opacity ?? 0.64 },
        ...markLine,
      }]
  chart.setOption({
    animation: false,
    textStyle: { fontFamily: 'Segoe UI, Microsoft YaHei UI, sans-serif' },
    grid: { left: 72, right: 38, top: groups && (style.legend ?? props.data.show_legend !== false) ? 52 : 24,
      bottom: 90, show: style.grid ?? Boolean(props.data.grid) },
    ...(style.title ? { title: { text: style.title, left: 'center' } } : {}),
    ...(groups ? { legend: { type: 'scroll', top: 4, show: style.legend ?? props.data.show_legend !== false } } : {}),
    xAxis: { type: 'value', name: style.xlabel ?? x_label, nameLocation: 'middle', nameGap: 29, scale: true,
      min: style.x_min ?? props.data.x_min ?? undefined, max: style.x_max ?? props.data.x_max ?? undefined },
    yAxis: { type: 'value', name: style.ylabel ?? y_label, nameLocation: 'middle', nameGap: 51, scale: true,
      min: style.y_min ?? props.data.y_min ?? undefined, max: style.y_max ?? props.data.y_max ?? undefined },
    tooltip: { trigger: 'item', renderMode: 'richText' },
    ...(props.selectable ? { brush: { xAxisIndex: 0, yAxisIndex: 0, brushType: 'rect', transformable: false } } : {}),
    dataZoom: [{ type: 'inside' }, { type: 'slider', bottom: 8, height: 20 }],
    series,
  })
  if (props.selectable || sourceRows) {
    chart.on('click', event => {
      if (event.componentType !== 'series') return
      const row = sourceRows?.[event.seriesIndex ?? 0]?.[event.dataIndex]
      if (row !== undefined) emit('sourceRow', row)
      else if (props.selectable) emit('point', event.dataIndex)
    })
  }
  if (!groups && !props.selectable && singlePoints && singleRows) {
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity
    for (let i = 0; i < singlePoints.length; i += 2) {
      minX = Math.min(minX, singlePoints[i]); maxX = Math.max(maxX, singlePoints[i])
      minY = Math.min(minY, singlePoints[i + 1]); maxY = Math.max(maxY, singlePoints[i + 1])
    }
    chart.getZr().on('click', raw => {
      const event = raw as typeof raw & { offsetX?: number; offsetY?: number; zrX?: number; zrY?: number }
      const pixelX = event.offsetX ?? event.zrX
      const pixelY = event.offsetY ?? event.zrY
      if (pixelX === undefined || pixelY === undefined || !chart) return
      const [x, y] = chart.convertFromPixel({ gridIndex: 0 }, [pixelX, pixelY]) as number[]
      if (!Number.isFinite(x) || !Number.isFinite(y)) return
      let nearest = -1, distance = Infinity
      for (let i = 0; i < singleRows.length; i++) {
        const dx = (singlePoints[i * 2] - x) / Math.max(maxX - minX, 1e-12)
        const dy = (singlePoints[i * 2 + 1] - y) / Math.max(maxY - minY, 1e-12)
        const candidate = dx * dx + dy * dy
        if (candidate < distance) { distance = candidate; nearest = i }
      }
      if (nearest < 0) return
      const pixel = chart.convertToPixel({ gridIndex: 0 },
        [singlePoints[nearest * 2], singlePoints[nearest * 2 + 1]]) as number[]
      const pixelDistance = Math.hypot(pixel[0] - pixelX, pixel[1] - pixelY)
      if (pixelDistance <= 12) emit('sourceRow', singleRows[nearest])
    })
  }
  if (props.selectable) {
    chart.on('brushEnd', (event: unknown) => {
      const area = (event as { areas?: { range?: number[][] }[] }).areas?.[0]
      if (!area?.range || !chart) return
      const [[x1, x2], [y1, y2]] = area.range
      const start = chart.convertFromPixel({ gridIndex: 0 }, [x1, y1]) as number[]
      const end = chart.convertFromPixel({ gridIndex: 0 }, [x2, y2]) as number[]
      emit('region', [Math.min(start[0], end[0]), Math.max(start[0], end[0]),
        Math.min(start[1], end[1]), Math.max(start[1], end[1])])
      chart.dispatchAction({ type: 'takeGlobalCursor', key: 'brush', brushOption: { brushType: false } })
    })
  }
  observer = new ResizeObserver(() => chart?.resize())
  observer.observe(container.value!)
})
onBeforeUnmount(() => { observer?.disconnect(); chart?.dispose() })

defineExpose({
  selectRegion: () => chart?.dispatchAction({
    type: 'takeGlobalCursor', key: 'brush', brushOption: { brushType: 'rect', brushMode: 'single' },
  }),
  snapshot: () => chart?.getDataURL({ pixelRatio: 1, backgroundColor: '#fff' }).split(',')[1] })
</script>

<template>
  <div ref="container" class="scatter" role="img" :aria-label="`${data.y_label} 对 ${data.x_label} 散点图`"></div>
</template>
