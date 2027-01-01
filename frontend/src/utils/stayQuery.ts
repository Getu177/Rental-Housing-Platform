/** 学生的租期意向，仅传明确日期和月数，不将模糊月份或租期范围伪装成确切计划。 */
import type { AgentFilters } from '@/types/agent'

export function stayQuery(date: unknown, months: unknown): Record<string, string> {
  const query: Record<string, string> = {}
  if (typeof date === 'string' && /^(?:\d{8}|\d{4}-\d{2}-\d{2})$/.test(date)) {
    const digits = date.replace(/-/g, '')
    const iso = digits.slice(0, 4) + '-' + digits.slice(4, 6) + '-' + digits.slice(6)
    const parsed = new Date(iso + 'T00:00:00Z')
    if (Number.isFinite(parsed.valueOf()) && parsed.toISOString().slice(0, 10) === iso) query.move_in_date = iso
  }
  if ((typeof months === 'string' || typeof months === 'number') &&
      /^[1-9]\d{0,2}$/.test(String(months)) && Number(months) <= 120) query.lease_months = String(months)
  return query
}

export function agentStayQuery(filters: AgentFilters): Record<string, string> {
  const exact = filters.min_lease_months != null && filters.min_lease_months === filters.max_lease_months
  return stayQuery(filters.available_from, exact ? filters.min_lease_months : undefined)
}
