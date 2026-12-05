/** 工作台的记录、分页结果与操作回执。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
  entry?: EntryRow | Record<string, unknown> | null
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

/** 清疏复查查回：班组复查回执。 */
export type ReviewReceipt = {
  receipt_no: string
  idempotency_key: string
  case_id?: number
  transfer_no?: string
  team: string
  inspector?: string
  role: string
  delivery_order: number
  photo_taken_at?: string
  network_restored_at?: string
  submitted_at?: string
  delivered_at?: string
  reply_state: string
  qualified: boolean
  photo_count: number
  evidence_nos: string[]
  note?: string
}

/** 清疏复查查回：现场凭据 / 合格照片。 */
export type ReviewEvidence = {
  id: number
  evidence_no: string
  case_id: number | null
  transfer_no: string | null
  receipt_no: string | null
  team: string
  kind: string
  file_name: string
  photo_hash?: string
  point_code: string
  location: string
  lng?: string
  lat?: string
  taken_at?: string
  uploaded_at?: string
  qualified: boolean
  facility_identified: boolean
  facility_code?: string
  status: string
  remark?: string
}

/** 清疏复查办理单（同一转办 + 同一点位的同次办理）。 */
export type ReviewCase = {
  id: number
  case_no: string
  transfer_no: string
  title: string
  route: string
  facility_code: string
  facility_name?: string
  side: string
  point_code: string
  location: string
  lng?: string
  lat?: string
  aliases?: string[]
  source?: string
  dispatched_at?: string
  status: string
  lead_team: string | null
  lead_receipt_no: string | null
  confirm_operator?: string | null
  confirmed_at?: string | null
  recover_count?: number
  patrol_id?: number | null
  patrol_no?: string
  created_at?: string
  updated_at?: string
  receipts: ReviewReceipt[]
  events: { at: string; type: string; text: string }[]
  evidence_items?: ReviewEvidence[]
}

export type ReviewListResult<T> = { items: T[]; total: number }

export type ReviewActionResult = {
  ok: boolean
  message: string
  recovered?: boolean
  duplicate?: boolean
  created?: boolean
  already_confirmed?: boolean
  reply_interrupted?: boolean
  case?: ReviewCase
  evidence?: ReviewEvidence[]
  receipt?: ReviewReceipt
  patrol?: EntryRow
}

export type ReviewRecoverPayload = {
  credential?: string
  case_id?: number
  transfer_no?: string
  case_no?: string
  receipt_no?: string
  idempotency_key?: string
  point_code?: string
  facility_code?: string
  side?: string
}

export type ReviewSubmitPayload = {
  case_id?: number
  transfer_no?: string
  point_code?: string
  route?: string
  facility_code?: string
  facility_name?: string
  side?: string
  location?: string
  aliases?: string[]
  team: string
  inspector?: string
  idempotency_key?: string
  photo_taken_at?: string
  network_restored_at?: string
  note?: string
  interrupt_reply?: boolean
  transport_fault?: boolean
  evidence?: { file_name: string; taken_at?: string; kind?: string; qualified?: boolean; remark?: string }[]
}
