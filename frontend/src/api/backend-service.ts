import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type {
  ActionResult,
  EntryRow,
  OverviewResult,
  PageResult,
  ReviewActionResult,
  ReviewCase,
  ReviewEvidence,
  ReviewListResult,
  ReviewRecoverPayload,
  ReviewSubmitPayload,
} from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// ===== 清疏复查查回 =====

const REVIEW_BASE = '/api/review-recovery'

async function reviewJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await request(`${REVIEW_BASE}${path}`, init)
  if (!response.ok) {
    let detail = `接口返回 ${response.status}`
    try {
      const body = await response.json() as { detail?: string }
      if (body.detail) detail = body.detail
    } catch {
      /* 忽略非 JSON 错误体 */
    }
    throw new Error(detail)
  }
  return (await response.json()) as T
}

export function listReviewCases(keyword = '', status = ''): Promise<ReviewListResult<ReviewCase>> {
  const query = new URLSearchParams()
  if (keyword) query.set('keyword', keyword)
  if (status) query.set('status', status)
  const suffix = query.toString() ? `?${query.toString()}` : ''
  return reviewJson(`/cases${suffix}`)
}

export function getReviewCase(caseId: number): Promise<ReviewCase> {
  return reviewJson(`/cases/${caseId}`)
}

export function listReviewEvidence(params: {
  keyword?: string
  status?: string
  facility_identified?: boolean
  case_id?: number
} = {}): Promise<ReviewListResult<ReviewEvidence>> {
  const query = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== '') query.set(key, String(value))
  })
  const suffix = query.toString() ? `?${query.toString()}` : ''
  return reviewJson(`/evidence${suffix}`)
}

export function listPatrolTodos(): Promise<ReviewListResult<EntryRow>> {
  return reviewJson('/patrol-todos')
}

export function recoverReview(payload: ReviewRecoverPayload): Promise<ReviewActionResult> {
  return reviewJson('/recover', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function submitReview(payload: ReviewSubmitPayload): Promise<ReviewActionResult> {
  return reviewJson('/submit', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function continueReviewCase(caseId: number, operator = '巡查员'): Promise<ReviewActionResult> {
  return reviewJson(`/cases/${caseId}/continue`, {
    method: 'POST',
    body: JSON.stringify({ operator }),
  })
}

export function resetReviewDemo(): Promise<ActionResult> {
  return reviewJson('/reset-demo', { method: 'POST' })
}
