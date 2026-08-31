<script setup lang="ts">
/**
 * MarkdownView - 严格 Markdown 渲染组件（markdown-it）
 *
 * - html: false 禁止内嵌 HTML（防注入，保证输出安全、规范）
 * - linkify: true 自动识别 URL 链接
 * - breaks: true 单换行渲染为 <br>，适合聊天式长文
 * 样式参考 DeepSeek 网页端：层级标题、列表、表格、引用、代码块等。
 */
import { computed } from 'vue'
import MarkdownIt from 'markdown-it'

const md = new MarkdownIt({
  html: false,
  linkify: true,
  breaks: true,
  typographer: false,
})

const props = defineProps<{ source: string }>()

const rendered = computed(() => md.render(props.source || ''))
</script>

<template>
  <div class="md-view" v-html="rendered" />
</template>

<style scoped>
.md-view {
  font-size: 14px;
  line-height: 1.75;
  color: var(--zs-text);
  word-break: break-word;
  overflow-wrap: break-word;
}
/* ===== 标题 ===== */
.md-view :deep(h1) {
  font-size: 1.35em;
  font-weight: 700;
  margin: 0.8em 0 0.5em;
  padding-bottom: 0.3em;
  border-bottom: 1px solid var(--zs-border);
}
.md-view :deep(h2) {
  font-size: 1.22em;
  font-weight: 700;
  margin: 0.9em 0 0.45em;
  padding-bottom: 0.25em;
  border-bottom: 1px solid var(--zs-border);
}
.md-view :deep(h3) {
  font-size: 1.1em;
  font-weight: 700;
  margin: 0.85em 0 0.4em;
}
.md-view :deep(h4),
.md-view :deep(h5),
.md-view :deep(h6) {
  font-size: 1em;
  font-weight: 700;
  margin: 0.8em 0 0.35em;
}
.md-view :deep(h1:first-child),
.md-view :deep(h2:first-child),
.md-view :deep(h3:first-child) {
  margin-top: 0;
}
/* ===== 段落 / 换行 ===== */
.md-view :deep(p) {
  margin: 0.5em 0;
}
.md-view :deep(p:first-child) {
  margin-top: 0;
}
.md-view :deep(p:last-child) {
  margin-bottom: 0;
}
/* ===== 强调 ===== */
.md-view :deep(strong) {
  font-weight: 700;
}
.md-view :deep(em) {
  font-style: italic;
}
.md-view :deep(del) {
  text-decoration: line-through;
}
/* ===== 链接 ===== */
.md-view :deep(a) {
  color: var(--zs-primary);
  text-decoration: none;
  word-break: break-all;
}
.md-view :deep(a:hover) {
  text-decoration: underline;
}
/* ===== 列表 ===== */
.md-view :deep(ul),
.md-view :deep(ol) {
  margin: 0.5em 0;
  padding-left: 1.5em;
}
.md-view :deep(li) {
  margin: 0.25em 0;
}
.md-view :deep(li > ul),
.md-view :deep(li > ol) {
  margin: 0.1em 0;
}
/* ===== 代码 ===== */
.md-view :deep(code) {
  font-family: 'JetBrains Mono', Consolas, 'Courier New', monospace;
  font-size: 0.88em;
  background: #f2f4f7;
  color: #c7254e;
  padding: 0.15em 0.35em;
  border-radius: 4px;
}
.md-view :deep(pre) {
  background: #f6f8fa;
  border: 1px solid var(--zs-border);
  border-radius: 8px;
  padding: 12px 14px;
  overflow-x: auto;
  margin: 0.6em 0;
}
.md-view :deep(pre code) {
  background: transparent;
  color: #24292f;
  padding: 0;
  font-size: 13px;
  line-height: 1.6;
}
/* ===== 引用 ===== */
.md-view :deep(blockquote) {
  margin: 0.6em 0;
  padding: 8px 14px;
  border-left: 4px solid var(--zs-primary);
  background: #f5f8ff;
  color: var(--zs-text-secondary);
  border-radius: 0 8px 8px 0;
}
.md-view :deep(blockquote p) {
  margin: 0.3em 0;
}
/* ===== 表格 ===== */
.md-view :deep(table) {
  width: 100%;
  border-collapse: collapse;
  margin: 0.6em 0;
  font-size: 13px;
  display: block;
  overflow-x: auto;
  max-width: 100%;
}
.md-view :deep(th) {
  background: #f6f8fa;
  font-weight: 600;
  text-align: left;
  padding: 8px 12px;
  border: 1px solid var(--zs-border);
}
.md-view :deep(td) {
  padding: 8px 12px;
  border: 1px solid var(--zs-border);
}
.md-view :deep(tr:nth-child(even) td) {
  background: #fafbfc;
}
/* ===== 分割线 ===== */
.md-view :deep(hr) {
  border: none;
  border-top: 1px solid var(--zs-border);
  margin: 0.8em 0;
}
/* ===== 图片 ===== */
.md-view :deep(img) {
  max-width: 100%;
  border-radius: 8px;
}
/* ===== 其他 ===== */
.md-view :deep(kbd) {
  font-family: inherit;
  background: #f2f4f7;
  border: 1px solid var(--zs-border);
  border-bottom-width: 2px;
  border-radius: 4px;
  padding: 0.1em 0.4em;
  font-size: 0.85em;
}
</style>
