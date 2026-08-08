<script setup lang="ts">
import { computed } from 'vue'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { ScatterChart } from 'echarts/charts'
import {
  GridComponent,
  TooltipComponent,
  VisualMapComponent,
} from 'echarts/components'
import type { ComposeOption } from 'echarts/core'
import type { ScatterSeriesOption } from 'echarts/charts'
import type {
  GridComponentOption,
  TooltipComponentOption,
  VisualMapComponentOption,
} from 'echarts/components'

use([
  CanvasRenderer,
  ScatterChart,
  GridComponent,
  TooltipComponent,
  VisualMapComponent,
])

export interface AnomalyPoint {
  x: number
  y: number
  value: number
  label?: string
}

const props = withDefaults(
  defineProps<{
    data: AnomalyPoint[]
    height?: string
  }>(),
  {
    height: '300px',
  },
)

const isEmpty = computed(() => !props.data || props.data.length === 0)

const valueRange = computed<[number, number]>(() => {
  if (props.data.length === 0) return [0, 1]
  const vals = props.data.map((d) => d.value)
  return [Math.min(...vals), Math.max(...vals)]
})

type ECOption = ComposeOption<
  | ScatterSeriesOption
  | GridComponentOption
  | TooltipComponentOption
  | VisualMapComponentOption
>

const option = computed<ECOption>(() => {
  const [min, max] = valueRange.value
  const range = max - min || 1
  return {
    backgroundColor: 'transparent',
    tooltip: {
      formatter: (params: any) => {
        const p = params.data
        const html = `<div style="font-weight:600">${p[3] ?? '异常点'}</div>
          <div style="margin-top:4px">X: <span style="font-weight:700">${p[0].toFixed(3)}</span></div>
          <div>Y: <span style="font-weight:700">${p[1].toFixed(3)}</span></div>
          <div>异常值: <span style="font-weight:700;color:#ef4444">${p[2].toFixed(4)}</span></div>`
        return html
      },
    },
    grid: { left: 56, right: 24, top: 24, bottom: 70 },
    xAxis: {
      type: 'value',
      name: 'X',
      nameLocation: 'middle',
      nameGap: 28,
      scale: true,
      axisLine: { lineStyle: { color: '#6b7280' } },
      axisLabel: { color: '#6b7280', fontSize: 11 },
      splitLine: { lineStyle: { type: 'dashed', color: '#e5e7eb' } },
    },
    yAxis: {
      type: 'value',
      name: 'Y',
      nameLocation: 'middle',
      nameGap: 36,
      scale: true,
      axisLine: { lineStyle: { color: '#6b7280' } },
      axisLabel: { color: '#6b7280', fontSize: 11 },
      splitLine: { lineStyle: { type: 'dashed', color: '#e5e7eb' } },
    },
    visualMap: {
      min,
      max,
      calculable: true,
      orient: 'horizontal',
      left: 'center',
      bottom: 16,
      textStyle: { fontSize: 11, color: '#6b7280' },
      inRange: {
        color: ['#10b981', '#84cc16', '#fbbf24', '#f97316', '#ef4444', '#b91c1c'],
      },
    },
    series: [
      {
        type: 'scatter',
        data: props.data.map((d) => [d.x, d.y, d.value, d.label ?? '异常点']),
        symbolSize: (val: any) => {
          const v = Array.isArray(val) ? val[2] : 0
          const norm = (v - min) / range
          return 10 + norm * 18
        },
        itemStyle: {
          opacity: 0.85,
          borderColor: '#fff',
          borderWidth: 1,
        },
        emphasis: {
          itemStyle: {
            borderColor: '#1a56a8',
            borderWidth: 2,
            shadowBlur: 8,
            shadowColor: 'rgba(26, 86, 168, 0.3)',
          },
        },
      },
    ],
  }
})
</script>

<template>
  <div class="chart-container" :style="{ height }">
    <el-empty v-if="isEmpty" description="暂无异常点数据" :image-size="60" />
    <v-chart v-else class="chart" :option="option" autoresize />
  </div>
</template>

<style scoped>
.chart-container {
  width: 100%;
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
}
.chart {
  width: 100%;
  height: 100%;
}
</style>
