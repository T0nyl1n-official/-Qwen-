<script setup lang="ts">
import { computed } from 'vue'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { RadarChart } from 'echarts/charts'
import {
  RadarComponent,
  TooltipComponent,
  TitleComponent,
} from 'echarts/components'
import type { ComposeOption } from 'echarts/core'
import type { RadarSeriesOption } from 'echarts/charts'
import type {
  RadarComponentOption,
  TooltipComponentOption,
  TitleComponentOption,
} from 'echarts/components'
import type { HypothesisScores } from '@/types/api'

use([
  CanvasRenderer,
  RadarChart,
  RadarComponent,
  TooltipComponent,
  TitleComponent,
])

const props = withDefaults(
  defineProps<{
    scores: HypothesisScores | null
    height?: string
  }>(),
  {
    height: '300px',
  },
)

const isEmpty = computed(() => !props.scores)

const indicators = [
  { name: '创新性', key: 'novelty' as const, color: '#1a56a8' },
  { name: '可验证性', key: 'verifiability' as const, color: '#0ea5e9' },
  { name: '证据强度', key: 'evidence_strength' as const, color: '#10b981' },
  { name: '应用潜力', key: 'application_potential' as const, color: '#f59e0b' },
]

type ECOption = ComposeOption<
  | RadarSeriesOption
  | RadarComponentOption
  | TooltipComponentOption
  | TitleComponentOption
>

const option = computed<ECOption>(() => {
  const s = props.scores
  const valueArr = s ? indicators.map((i) => s[i.key] ?? 0) : []
  const overall = s?.overall ?? 0
  return {
    backgroundColor: 'transparent',
    title: {
      text: `${overall.toFixed(1)}`,
      subtext: '综合评分',
      left: 'center',
      top: 'center',
      itemGap: 4,
      textStyle: {
        fontSize: 32,
        fontWeight: 700,
        color:
          overall >= 80
            ? '#10b981'
            : overall >= 60
              ? '#1a56a8'
              : overall >= 40
                ? '#f59e0b'
                : '#ef4444',
      },
      subtextStyle: {
        fontSize: 12,
        color: '#6b7280',
      },
    },
    tooltip: {
      formatter: () => {
        if (!s) return ''
        let html = '<div style="font-weight:600;margin-bottom:4px">假设评分</div>'
        indicators.forEach((i) => {
          const v = s[i.key] ?? 0
          html += `<div style="display:flex;align-items:center;gap:8px;min-width:160px">
            <span style="display:inline-block;width:8px;height:8px;background:${i.color};border-radius:50%"></span>
            <span>${i.name}</span>
            <span style="margin-left:auto;font-weight:700;color:#1f2937">${v.toFixed(1)}</span>
          </div>`
        })
        html += `<div style="margin-top:6px;padding-top:6px;border-top:1px solid #e5e7eb;display:flex;align-items:center;justify-content:space-between;min-width:160px">
          <span style="font-weight:600">综合评分</span>
          <span style="font-weight:700;color:#1a56a8">${overall.toFixed(1)}</span>
        </div>`
        return html
      },
    },
    radar: {
      indicator: indicators.map((i) => ({ name: i.name, max: 100, min: 0 })),
      shape: 'polygon',
      splitNumber: 4,
      center: ['50%', '50%'],
      radius: '62%',
      axisName: {
        color: '#1f2937',
        fontSize: 12,
        fontWeight: 500,
        formatter: (name?: string) => {
          const ind = indicators.find((i) => i.name === name)
          if (!ind || !s || !name) return name ?? ''
          const v = s[ind.key] ?? 0
          return `${name}\n{score|${v.toFixed(0)}}`
        },
        rich: {
          score: {
            color: '#1a56a8',
            fontWeight: 700,
            fontSize: 13,
            padding: [2, 0, 0, 0],
          },
        },
      },
      splitArea: {
        areaStyle: {
          color: ['rgba(26, 86, 168, 0.02)', 'rgba(26, 86, 168, 0.05)'],
        },
      },
      axisLine: { lineStyle: { color: '#cbd5e1' } },
      splitLine: { lineStyle: { color: '#e5e7eb' } },
    },
    series: [
      {
        type: 'radar',
        data: [
          {
            value: valueArr,
            name: '假设评分',
            symbol: 'circle',
            symbolSize: 6,
            lineStyle: {
              width: 2,
              color: '#1a56a8',
            },
            itemStyle: {
              color: '#1a56a8',
              borderColor: '#fff',
              borderWidth: 1,
            },
            areaStyle: {
              color: {
                type: 'radial',
                x: 0.5,
                y: 0.5,
                r: 0.65,
                colorStops: [
                  { offset: 0, color: 'rgba(14, 165, 233, 0.35)' },
                  { offset: 1, color: 'rgba(26, 86, 168, 0.15)' },
                ],
              },
            },
          },
        ],
      },
    ],
  }
})
</script>

<template>
  <div class="chart-container" :style="{ height }">
    <el-empty v-if="isEmpty" description="暂无评分数据" :image-size="60" />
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
