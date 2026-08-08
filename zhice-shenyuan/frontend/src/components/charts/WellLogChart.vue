<script setup lang="ts">
import { computed } from 'vue'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart } from 'echarts/charts'
import {
  GridComponent,
  TooltipComponent,
  LegendComponent,
} from 'echarts/components'
import type { ComposeOption } from 'echarts/core'
import type { LineSeriesOption } from 'echarts/charts'
import type {
  GridComponentOption,
  TooltipComponentOption,
  LegendComponentOption,
} from 'echarts/components'

use([CanvasRenderer, LineChart, GridComponent, TooltipComponent, LegendComponent])

export interface WellLogPoint {
  depth: number
  gr: number
  rt: number
  ac: number
  den: number
  cnl: number
}

const props = withDefaults(
  defineProps<{
    data: WellLogPoint[]
    height?: string
  }>(),
  {
    height: '300px',
  },
)

interface CurveDef {
  name: string
  key: keyof Omit<WellLogPoint, 'depth'>
  color: string
  unit: string
  xIndex: number
}

const curves: CurveDef[] = [
  { name: 'GR', key: 'gr', color: '#22c55e', unit: 'API', xIndex: 0 },
  { name: 'RT', key: 'rt', color: '#ef4444', unit: 'Ω·m', xIndex: 1 },
  { name: 'AC', key: 'ac', color: '#3b82f6', unit: 'μs/ft', xIndex: 2 },
  { name: 'DEN', key: 'den', color: '#a855f7', unit: 'g/cc', xIndex: 3 },
  { name: 'CNL', key: 'cnl', color: '#f59e0b', unit: '%', xIndex: 4 },
]

const isEmpty = computed(() => !props.data || props.data.length === 0)

const sortedData = computed(() =>
  [...props.data].sort((a, b) => a.depth - b.depth),
)

type ECOption = ComposeOption<
  | LineSeriesOption
  | GridComponentOption
  | TooltipComponentOption
  | LegendComponentOption
>

const option = computed<ECOption>(() => {
  const data = sortedData.value
  const axisOffset = 30
  return {
    backgroundColor: 'transparent',
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'line', lineStyle: { color: '#94a3b8', type: 'dashed' } },
      formatter: (params: any) => {
        if (!Array.isArray(params) || params.length === 0) return ''
        const depth = params[0]?.data?.[1]
        let html = `<div style="font-weight:600;margin-bottom:4px">深度: ${depth?.toFixed(2)} m</div>`
        params.forEach((p: any) => {
          const def = curves[p.seriesIndex]
          const v = p.data?.[0]
          html += `<div style="display:flex;align-items:center;gap:6px">
            <span style="display:inline-block;width:8px;height:8px;background:${def?.color};border-radius:50%"></span>
            <span style="color:${def?.color}">${def?.name}</span>
            <span style="margin-left:auto;color:#1f2937;font-weight:600">${typeof v === 'number' ? v.toFixed(3) : v} ${def?.unit}</span>
          </div>`
        })
        return html
      },
    },
    legend: {
      data: curves.map((c) => c.name),
      bottom: 4,
      textStyle: { fontSize: 11 },
      itemWidth: 14,
      itemHeight: 8,
    },
    grid: {
      left: 64,
      right: 24,
      top: 30 + curves.length * axisOffset,
      bottom: 40,
    },
    xAxis: curves.map((c, i) => ({
      type: 'value',
      name: c.name,
      nameLocation: 'middle',
      nameGap: 22,
      position: 'top',
      offset: i * axisOffset,
      scale: true,
      axisLine: { lineStyle: { color: c.color } },
      axisLabel: { color: c.color, fontSize: 10, hideOverlap: true },
      axisTick: { lineStyle: { color: c.color } },
      nameTextStyle: { color: c.color, fontSize: 11, fontWeight: 'bold' },
      splitLine: { show: i === 0, lineStyle: { type: 'dashed', color: '#e5e7eb' } },
    })) as any,
    yAxis: {
      type: 'value',
      name: '深度 (m)',
      nameLocation: 'middle',
      nameGap: 44,
      inverse: true,
      scale: true,
      axisLine: { lineStyle: { color: '#6b7280' } },
      axisLabel: { color: '#6b7280', fontSize: 11 },
      splitLine: { lineStyle: { type: 'dashed', color: '#e5e7eb' } },
    },
    series: curves.map((c) => ({
      name: c.name,
      type: 'line',
      xAxisIndex: c.xIndex,
      yAxisIndex: 0,
      showSymbol: false,
      smooth: false,
      sampling: 'lttb',
      lineStyle: { width: 1.5, color: c.color },
      itemStyle: { color: c.color },
      emphasis: { focus: 'series' },
      data: data.map((d) => [d[c.key], d.depth]),
    })) as any,
  }
})
</script>

<template>
  <div class="chart-container" :style="{ height }">
    <el-empty v-if="isEmpty" description="暂无测井数据" :image-size="60" />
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
