<script setup lang="ts">
import { computed } from 'vue'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { HeatmapChart } from 'echarts/charts'
import {
  GridComponent,
  TooltipComponent,
  VisualMapComponent,
} from 'echarts/components'
import type { ComposeOption } from 'echarts/core'
import type { HeatmapSeriesOption } from 'echarts/charts'
import type {
  GridComponentOption,
  TooltipComponentOption,
  VisualMapComponentOption,
} from 'echarts/components'

use([
  CanvasRenderer,
  HeatmapChart,
  GridComponent,
  TooltipComponent,
  VisualMapComponent,
])

const props = withDefaults(
  defineProps<{
    data: number[][]
    xLabels: string[]
    yLabels: string[]
    height?: string
  }>(),
  {
    height: '300px',
  },
)

const isEmpty = computed(
  () => !props.data || props.data.length === 0 || props.data[0].length === 0,
)

// 扁平化为 [xIndex, yIndex, value]
const flatData = computed(() => {
  const result: [number, number, number][] = []
  for (let yi = 0; yi < props.data.length; yi++) {
    const row = props.data[yi]
    for (let xi = 0; xi < row.length; xi++) {
      const v = row[xi]
      if (typeof v === 'number' && !Number.isNaN(v)) {
        result.push([xi, yi, v])
      }
    }
  }
  return result
})

const valueRange = computed<[number, number]>(() => {
  const vals = flatData.value.map((d) => d[2])
  if (vals.length === 0) return [0, 1]
  return [Math.min(...vals), Math.max(...vals)]
})

type ECOption = ComposeOption<
  | HeatmapSeriesOption
  | GridComponentOption
  | TooltipComponentOption
  | VisualMapComponentOption
>

const option = computed<ECOption>(() => {
  const [min, max] = valueRange.value
  return {
    backgroundColor: 'transparent',
    tooltip: {
      formatter: (params: any) => {
        const xi = params.data[0]
        const yi = params.data[1]
        const v = params.data[2]
        const xLabel = props.xLabels[xi] ?? xi
        const yLabel = props.yLabels[yi] ?? yi
        return `<div style="font-weight:600">${xLabel} / ${yLabel}</div>
          <div style="margin-top:4px">数值: <span style="font-weight:700;color:#1a56a8">${typeof v === 'number' ? v.toFixed(4) : v}</span></div>`
      },
    },
    grid: { left: 70, right: 24, top: 24, bottom: 56 },
    xAxis: {
      type: 'category',
      data: props.xLabels,
      name: 'CDP / 测线',
      nameLocation: 'middle',
      nameGap: 32,
      splitArea: { show: true },
      axisLabel: {
        color: '#6b7280',
        fontSize: 10,
        interval: Math.max(0, Math.floor(props.xLabels.length / 12) - 1),
      },
      axisLine: { lineStyle: { color: '#6b7280' } },
    },
    yAxis: {
      type: 'category',
      data: props.yLabels,
      name: '采样 / 时间',
      nameLocation: 'middle',
      nameGap: 52,
      splitArea: { show: true },
      axisLabel: {
        color: '#6b7280',
        fontSize: 10,
        interval: Math.max(0, Math.floor(props.yLabels.length / 12) - 1),
      },
      axisLine: { lineStyle: { color: '#6b7280' } },
    },
    visualMap: {
      min,
      max,
      calculable: true,
      orient: 'horizontal',
      left: 'center',
      bottom: 4,
      itemWidth: 14,
      itemHeight: 120,
      textStyle: { fontSize: 10, color: '#6b7280' },
      inRange: {
        color: [
          '#1e3a8a',
          '#1e40af',
          '#3b82f6',
          '#60a5fa',
          '#dbeafe',
          '#fef3c7',
          '#fde68a',
          '#fbbf24',
          '#f97316',
          '#ef4444',
          '#b91c1c',
        ],
      },
    },
    series: [
      {
        type: 'heatmap',
        data: flatData.value,
        emphasis: {
          itemStyle: { borderColor: '#1a56a8', borderWidth: 1 },
        },
        progressive: 1000,
      },
    ],
  }
})
</script>

<template>
  <div class="chart-container" :style="{ height }">
    <el-empty v-if="isEmpty" description="暂无地震属性数据" :image-size="60" />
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
