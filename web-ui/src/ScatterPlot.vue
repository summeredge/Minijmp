<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { init, use, type EChartsType } from 'echarts/core'
import { ScatterChart } from 'echarts/charts'
import { GridComponent, DataZoomComponent, TooltipComponent, BrushComponent, ToolboxComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import type { ChartData } from './bridge'

use([ScatterChart, GridComponent, DataZoomComponent, TooltipComponent, BrushComponent, ToolboxComponent, CanvasRenderer])
const props = defineProps<{ data: ChartData; selectable?: boolean }>()
const emit = defineEmits<{ point: [index: number]; region: [bounds: number[]] }>()
const container = ref<HTMLDivElement | null>(null)
let chart: EChartsType | null = null
let observer: ResizeObserver | null = null
onMounted(() => {
  chart = init(container.value!)
  chart.on('finished', () => container.value?.setAttribute('data-ready', 'true'))
  const { points: encoded, count, x_label, y_label } = props.data
  const raw = atob(encoded)
  const bytes = new Uint8Array(raw.length)
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i)
  const points = new Float64Array(bytes.buffer)
  chart.setOption({
    animation: false,
    textStyle: { fontFamily: 'Segoe UI, Microsoft YaHei UI, sans-serif' },
    grid: { left: 72, right: 38, top: 24, bottom: 90 },
    xAxis: { type: 'value', name: x_label, nameLocation: 'middle', nameGap: 29, scale: true },
    yAxis: { type: 'value', name: y_label, nameLocation: 'middle', nameGap: 51, scale: true },
    tooltip: { trigger: 'item', renderMode: 'richText' },
    ...(props.selectable ? { brush: { xAxisIndex: 0, yAxisIndex: 0, brushType: 'rect', transformable: false } } : {}),
    dataZoom: [{ type: 'inside' }, { type: 'slider', bottom: 8, height: 20 }],
    series: [{
      type: 'scatter', dimensions: ['X', 'Y'], data: points, large: !props.selectable && count >= 5000,
      progressive: 25_000, symbolSize: count >= 5000 ? 3 : 7,
      itemStyle: { color: '#087f74', opacity: 0.64 },
    }],
  })
  if (props.selectable) {
    chart.on('click', event => {
      if (event.componentType === 'series') emit('point', event.dataIndex)
    })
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
