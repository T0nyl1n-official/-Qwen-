/**
 * 后端时间解析工具。
 *
 * 后端数据库使用 SQLite，时间以 UTC 存储，但读回时丢失时区标记，
 * 接口返回形如 "2026-08-30T07:12:03" 的无时区字符串。
 * JS 会把这类字符串当作"本地时间"解析，导致显示与真实时间偏差
 * （如东八区少 8 小时）。本工具统一把无时区标记的字符串按 UTC 补齐
 * "Z"，再交给浏览器按用户当前时区换算为现实区域时间。
 */
export function toLocalDate(s: string): Date {
  const t = (s ?? '').trim()
  if (!t) return new Date()
  // 已含时区标记（Z / z / ±hh:mm）则直接解析
  const hasTz = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(t)
  return new Date(hasTz ? t : `${t}Z`)
}
