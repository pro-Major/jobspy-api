import type { Job } from "@/lib/types"

export function displayValue(value: string | number | boolean | null | undefined) {
  if (value === null || value === undefined || value === "") return "—"
  if (typeof value === "boolean") return value ? "Yes" : "No"
  return String(value)
}

export function formatSalary(job: Job) {
  if (job.min_amount == null && job.max_amount == null) return "—"
  const currency = job.currency ? `${job.currency} ` : ""
  const interval = job.interval ? ` / ${job.interval}` : ""
  if (job.min_amount != null && job.max_amount != null) {
    return `${currency}${job.min_amount.toLocaleString()} – ${job.max_amount.toLocaleString()}${interval}`
  }
  const amount = job.min_amount ?? job.max_amount
  return `${currency}${amount?.toLocaleString()}${interval}`
}

export function formatDate(value: string | null | undefined) {
  if (!value) return "—"
  return value.slice(0, 10)
}

export function formatJobType(value: string | null | undefined) {
  if (!value) return "—"
  return value.replace(/[_-]+/g, " ").replace(/\b\w/g, (char) => char.toUpperCase())
}
