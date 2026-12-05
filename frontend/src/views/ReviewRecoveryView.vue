<template>
  <section class="review-page" data-testid="review-recovery-page">
    <header class="page-head">
      <div>
        <h2>清疏复查查回</h2>
        <p class="page-desc">
          排水设施清疏复查的检查回执在服务端已受理后回复中断时，巡查员可按原转办号、回执凭据或设施点位
          查回同一次办理，保持原复查不变并接续确认；同巡查路线上位置不同的积水各自独立留证，不合并为重复复查。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="review-refresh" type="button" @click="loadAll()">刷新数据</button>
        <button class="btn ghost" data-testid="review-reset" type="button" @click="resetDemo">重置演示场景</button>
        <RouterLink class="btn primary review-link" data-testid="goto-patrol-top" to="/patrol">
          日常巡查列表核对
        </RouterLink>
      </div>
    </header>

    <p v-if="pageError" class="error-text page-error" role="alert" data-testid="page-error">{{ pageError }}</p>

    <!-- ① 查回入口 -->
    <div class="review-card recover-card">
      <h3>① 查回同次办理（回执中断恢复入口）</h3>
      <div class="recover-form">
        <input
          v-model="credential"
          class="recover-input"
          data-testid="recover-credential"
          placeholder="输入原转办号 / 回执号 / 幂等凭据 / 设施点位，例如 J58东侧"
          @keyup.enter="doRecover()"
        />
        <button class="btn primary" data-testid="recover-submit" type="button" :disabled="busy" @click="doRecover()">
          {{ busy ? '查回中…' : '查回原转办' }}
        </button>
      </div>
      <div class="quick-row">
        <span class="quick-label">快捷凭据：</span>
        <button class="btn chip-btn" data-testid="recover-quick-east" type="button" @click="quickRecover('J58东侧')">
          J58东侧（中断单）
        </button>
        <button class="btn chip-btn" data-testid="recover-quick-transfer" type="button" @click="quickRecover('ZB-J58-DONG-20261205-001')">
          原转办号 ZB-J58-DONG-20261205-001
        </button>
        <button class="btn chip-btn" data-testid="recover-quick-idem" type="button" @click="quickRecover('idem-j58e-east-team2-0936')">
          中断回执幂等凭据
        </button>
        <button class="btn chip-btn" data-testid="recover-quick-west" type="button" @click="quickRecover('J58西侧')">
          J58西侧（未办理）
        </button>
      </div>
      <p
        v-if="recoverMessage"
        class="recover-message"
        :class="recoverOk ? 'is-ok' : 'is-err'"
        role="status"
        data-testid="recover-message"
      >
        {{ recoverMessage }}
      </p>
    </div>

    <!-- ② 转办列表 -->
    <div class="review-card">
      <h3>② 清疏复查转办单（按现场点位独立去重）</h3>
      <div class="table-scroll">
        <table class="data-table review-table">
          <thead>
            <tr>
              <th>原转办号</th>
              <th>复查办理号</th>
              <th>位置 / 点位</th>
              <th>巡查路线</th>
              <th>办理状态</th>
              <th>实际主办</th>
              <th>回执 / 证据</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="c in cases"
              :key="c.id"
              :data-testid="`case-row-${c.id}`"
              :class="{ 'row-selected': selected?.id === c.id }"
            >
              <td class="mono strong" :data-testid="`case-transfer-${c.id}`">{{ c.transfer_no }}</td>
              <td class="mono">{{ c.case_no }}</td>
              <td>{{ c.side }}｜{{ c.location }}<br /><span class="muted mono">{{ c.point_code }}</span></td>
              <td>{{ c.route }}</td>
              <td><span class="status-badge" :data-status="c.status">{{ c.status }}</span></td>
              <td>
                <span v-if="c.lead_team" class="lead-text" :data-testid="`case-lead-${c.id}`">{{ c.lead_team }}</span>
                <span v-else class="muted" :data-testid="`case-lead-empty-${c.id}`">未认定（未办理）</span>
              </td>
              <td>{{ c.receipts.length }} 条回执 / {{ evidenceCountOf(c.id) }} 份证据</td>
              <td class="row-actions">
                <button class="link" :data-testid="`open-case-${c.id}`" type="button" @click="openCase(c.id)">
                  查回/查看
                </button>
                <button
                  v-if="canContinue(c)"
                  class="link link-strong"
                  :data-testid="`continue-list-${c.id}`"
                  type="button"
                  @click="continueCaseFromList(c.id)"
                >
                  接续确认
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- ③ 详情与接续 -->
    <div v-if="selected" class="review-card detail-card" data-testid="case-detail">
      <div class="detail-head">
        <div>
          <h3 class="detail-title">{{ selected.title }}</h3>
          <p class="transfer-line">
            原转办号：<strong class="mono" data-testid="detail-transfer-no">{{ selected.transfer_no }}</strong>
            <span class="muted">（复查办理号 {{ selected.case_no }}）</span>
          </p>
          <p class="muted detail-location">
            {{ selected.route }} · {{ selected.facility_name || selected.facility_code }} ·
            {{ selected.location }} · 点位 {{ selected.point_code }}
          </p>
        </div>
        <span class="status-badge big" :data-status="selected.status" data-testid="detail-status">{{ selected.status }}</span>
      </div>

      <div class="lead-banner" :class="{ confirmed: selected.status === '已确认' }" data-testid="lead-banner">
        <template v-if="selected.lead_team">
          <span class="lead-banner-label">实际成为主办的班组：</span>
          <strong class="lead-team-name" data-testid="lead-team">{{ selected.lead_team }}</strong>
          <span class="rule-note">
            认定规则：同一东侧转办以服务端首个实际送达并受理的合格回执所属班组为实际主办；
            照片拍摄先后、回执回复是否中断均不改变主办归属。
          </span>
        </template>
        <template v-else>
          <span class="lead-banner-label" data-testid="lead-team-empty">
            该点位尚无班组实际送达合格复查回执，转办保持「未办理」，不能提前接续确认。
          </span>
        </template>
      </div>

      <div v-if="selected.id === 1" class="order-note" data-testid="order-note">
        <strong>本组时序核对：</strong>
        东侧清疏一班 <b>先拍摄</b>（09:12:05），但联网恢复较晚（09:42:00）；
        东侧清疏二班 <b>先恢复联网</b>（09:36:00），09:36:09 首个实际送达，
        其检查回执随即回复中断。查回后接续，主办为<span class="lead-inline">东侧清疏二班</span>；
        一班 09:42 补传的合格照片作为独立证据保留。
      </div>

      <h4 class="section-title">两个班组的复查回执（均为实际检查、合格照片）</h4>
      <div class="receipt-grid">
        <article
          v-for="r in selected.receipts"
          :key="r.receipt_no"
          class="receipt-card"
          :class="{ 'receipt-lead': r.role === '主办班组' }"
          :data-testid="`receipt-card-${r.receipt_no}`"
        >
          <header class="receipt-head">
            <span class="team-name" :data-testid="`team-name-${r.team}`">{{ r.team }}</span>
            <span
              class="role-badge"
              :class="r.role === '主办班组' ? 'role-lead' : 'role-evidence'"
              :data-testid="r.role === '主办班组' ? 'receipt-role-lead' : 'receipt-role-evidence'"
            >
              {{ r.role }}
            </span>
            <span class="reply-badge" :data-reply="r.reply_state" data-testid="receipt-reply-state">
              {{ r.reply_state === '中断' ? '检查回执回复中断' : r.reply_state }}
            </span>
          </header>
          <dl class="receipt-meta">
            <dt>回执号</dt><dd class="mono">{{ r.receipt_no }}</dd>
            <dt>检查人</dt><dd>{{ r.inspector || '—' }}</dd>
            <dt>拍摄时间</dt><dd>{{ r.photo_taken_at || '—' }}<span v-if="isEarliestPhoto(r)" class="order-tag">两组最早拍摄</span></dd>
            <dt>恢复联网</dt><dd>{{ r.network_restored_at || '—' }}<span v-if="isEarliestNetwork(r)" class="order-tag tag-network">最先恢复联网</span></dd>
            <dt>实际送达</dt><dd>{{ r.delivered_at || r.submitted_at || '—' }}（第 {{ r.delivery_order }} 个送达）</dd>
            <dt>合格照片</dt><dd>{{ r.photo_count }} 份</dd>
          </dl>
          <div class="photo-chip-row">
            <span v-for="no in r.evidence_nos" :key="no" class="photo-chip" :data-testid="`photo-chip-${no}`">
              📷 {{ no }}
            </span>
          </div>
          <p class="receipt-note">{{ r.note }}</p>
        </article>
        <p v-if="!selected.receipts.length" class="empty-state" data-testid="no-receipts">
          该转办暂无复查回执与现场证据，等待对应班组现场复查后提交。
        </p>
      </div>

      <div v-if="caseEvidence.length" class="evidence-block">
        <h4 class="section-title">现场材料明细（另一组材料作为独立证据保留，不被主办单吞并）</h4>
        <div class="evidence-grid">
          <article
            v-for="e in caseEvidence"
            :key="e.id"
            class="evidence-card"
            :class="{ 'evidence-independent': e.status === '独立证据留存' }"
            :data-testid="`case-evidence-${e.evidence_no}`"
          >
            <div class="evidence-head">
              <span class="evidence-no mono">{{ e.evidence_no }}</span>
              <span class="tag" :class="evidenceTagClass(e.status)" :data-testid="`case-evidence-status-${e.evidence_no}`">{{ e.status }}</span>
            </div>
            <div class="evidence-photo" aria-hidden="true">
              <span class="photo-icon">🖼️</span>
              <span class="photo-file">{{ e.file_name }}</span>
            </div>
            <dl class="evidence-meta">
              <dt>班组</dt><dd>{{ e.team }}</dd>
              <dt>点位</dt><dd>{{ e.point_code }}｜{{ e.location }}</dd>
              <dt>拍摄时间</dt><dd>{{ e.taken_at }}</dd>
              <dt>凭据性质</dt><dd>{{ e.kind }}（{{ e.qualified ? '合格' : '待核' }}）</dd>
            </dl>
            <p v-if="e.remark" class="evidence-remark">{{ e.remark }}</p>
          </article>
        </div>
      </div>

      <div class="detail-actions">
        <button
          class="btn primary btn-large"
          data-testid="continue-confirm"
          type="button"
          :disabled="busy || selected.status === '已确认' || !selected.lead_team"
          @click="continueSelected"
        >
          {{ selected.status === '已确认' ? '原复查已确认（无第二份记录）' : '保持原复查办理并点击接续确认' }}
        </button>
        <span v-if="continueMessage" class="action-message" :class="continueOk ? 'is-ok' : 'is-err'" data-testid="continue-message">
          {{ continueMessage }}
        </span>
      </div>

      <details class="submit-box" data-testid="submit-box">
        <summary>提交 / 补传复查回执（可复现「一次实际提交成功后中断回复」）</summary>
        <form class="submit-form" @submit.prevent="submitReceipt">
          <label class="form-field">
            <span>班组</span>
            <input v-model="submitForm.team" data-testid="submit-team" placeholder="如：东侧清疏一班" />
          </label>
          <label class="form-field">
            <span>检查人</span>
            <input v-model="submitForm.inspector" data-testid="submit-inspector" placeholder="检查人姓名" />
          </label>
          <label class="form-field form-field-wide">
            <span>现场照片文件名（逗号分隔，作为合格照片凭据）</span>
            <input v-model="submitForm.photos" data-testid="submit-photos" placeholder="J58东侧_补拍_01.jpg, J58东侧_补拍_02.jpg" />
          </label>
          <label class="form-check">
            <input v-model="submitForm.interrupt" type="checkbox" data-testid="submit-interrupt" />
            <span>模拟本次提交在服务端成功受理后中断回复（随后可用查回找回原转办号）</span>
          </label>
          <div class="submit-actions">
            <button class="btn primary" data-testid="submit-receipt" type="submit" :disabled="busy">提交复查回执</button>
            <button class="btn" data-testid="recover-after-interrupt" type="button" @click="recoverAfterSubmit">
              中断后立即查回
            </button>
          </div>
          <p v-if="submitMessage" class="action-message" :class="submitOk ? 'is-ok' : 'is-err'" data-testid="submit-message">
            {{ submitMessage }}
          </p>
        </form>
      </details>

      <div class="timeline-block">
        <h4 class="section-title">办理时间线（同次办理全程留痕）</h4>
        <ol class="event-timeline" data-testid="event-timeline">
          <li v-for="(ev, i) in selected.events" :key="i" :data-testid="`event-item-${i}`">
            <time class="mono">{{ ev.at }}</time>
            <span class="event-type">{{ ev.type }}</span>
            <span class="event-text">{{ ev.text }}</span>
          </li>
        </ol>
      </div>
    </div>

    <!-- ④ 凭据登记簿 -->
    <div class="review-card">
      <h3>③ 现场凭据登记簿（可查、独立留存）</h3>
      <div class="evidence-filter">
        <button
          class="btn chip-btn"
          :class="{ 'btn-active': evidenceFilter === 'all' }"
          data-testid="ev-filter-all"
          type="button"
          @click="evidenceFilter = 'all'"
        >全部凭据（{{ evidenceAll.length }}）</button>
        <button
          class="btn chip-btn"
          :class="{ 'btn-active': evidenceFilter === 'unidentified' }"
          data-testid="ev-filter-unidentified"
          type="button"
          @click="evidenceFilter = 'unidentified'"
        >设施未辨认</button>
        <button
          class="btn chip-btn"
          :class="{ 'btn-active': evidenceFilter === 'independent' }"
          data-testid="ev-filter-independent"
          type="button"
          @click="evidenceFilter = 'independent'"
        >另一班组独立材料</button>
      </div>
      <div class="table-scroll">
        <table class="data-table review-table">
          <thead>
            <tr>
              <th>凭据编号</th>
              <th>类型</th>
              <th>关联转办</th>
              <th>班组</th>
              <th>点位 / 位置</th>
              <th>拍摄时间</th>
              <th>设施辨认</th>
              <th>凭据状态</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="e in filteredEvidence"
              :key="e.id"
              :data-testid="`evidence-row-${e.evidence_no}`"
              :class="{ 'row-unidentified': !e.facility_identified }"
            >
              <td class="mono strong">{{ e.evidence_no }}</td>
              <td>{{ e.kind }}</td>
              <td class="mono">{{ e.transfer_no || '—' }}</td>
              <td>{{ e.team }}</td>
              <td>{{ e.point_code }}<br /><span class="muted">{{ e.location }}</span></td>
              <td class="mono">{{ e.taken_at || '—' }}</td>
              <td>
                <span class="tag" :class="e.facility_identified ? 'tag-ok' : 'tag-warn'" data-testid="evidence-identified">
                  {{ e.facility_identified ? (e.facility_code || '已辨认') : '未辨认' }}
                </span>
              </td>
              <td>
                <span class="tag" :class="evidenceTagClass(e.status)" :data-testid="`evidence-status-${e.evidence_no}`">
                  {{ e.status }}
                </span>
              </td>
            </tr>
            <tr v-if="!filteredEvidence.length">
              <td colspan="8" class="empty-state">当前筛选下没有现场凭据。</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="guard-note" data-testid="unidentified-guard">
        守卫规则：尚未辨认设施的记录（如 EV-UNK-20261205-01）只保留可查询的现场凭据与坐标，
        状态停留在「待辨认」，不得关联转办、不得先标为完成。
      </p>
    </div>

    <!-- ⑤ 巡查待办回写 -->
    <div class="review-card">
      <h3>④ 设施查回结果回写 · 日常巡查待办</h3>
      <div class="table-scroll">
        <table class="data-table review-table" data-testid="patrol-writeback-table">
          <thead>
            <tr>
              <th>巡查编号</th>
              <th>巡查路线</th>
              <th>点位位置</th>
              <th>关联转办号</th>
              <th>实际主办班组</th>
              <th>现场证据</th>
              <th>办理状态</th>
              <th>巡查状态</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="p in patrolRows" :key="String(p.id)" :data-testid="`patrol-row-${p.id}`" :data-status="String(p.status)">
              <td class="mono strong">{{ text(p, '巡查编号') }}</td>
              <td>{{ text(p, '巡查路线') }}</td>
              <td>{{ text(p, '点位位置') }}</td>
              <td class="mono" data-testid="patrol-transfer-no">{{ text(p, '关联转办号') }}</td>
              <td data-testid="patrol-lead-team">{{ text(p, '实际主办班组') }}</td>
              <td class="evidence-cell">{{ text(p, '现场证据') }}</td>
              <td><span class="status-badge" :data-status="text(p, '办理状态')">{{ text(p, '办理状态') }}</span></td>
              <td>{{ String(p.status) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="page-actions patrol-actions">
        <RouterLink class="btn primary" data-testid="goto-patrol-list" to="/patrol">
          从日常巡查列表页核对原转办号 / 实际主办 / 现场证据
        </RouterLink>
        <RouterLink class="btn" data-testid="goto-drainage-list" to="/drainage">前往排水设施列表</RouterLink>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import {
  continueReviewCase,
  listPatrolTodos,
  listReviewCases,
  listReviewEvidence,
  recoverReview,
  resetReviewDemo,
  submitReview,
} from '@/api/backend-service'
import type {
  EntryRow,
  ReviewCase,
  ReviewEvidence,
  ReviewRecoverPayload,
} from '@/data/types'

const busy = ref(false)
const pageError = ref('')

const cases = ref<ReviewCase[]>([])
const evidenceAll = ref<ReviewEvidence[]>([])
const patrolRows = ref<EntryRow[]>([])
const selected = ref<ReviewCase | null>(null)

const credential = ref('J58东侧')
const recoverMessage = ref('')
const recoverOk = ref(false)

const continueMessage = ref('')
const continueOk = ref(false)

const submitMessage = ref('')
const submitOk = ref(false)
const lastSubmitIdem = ref('')

const evidenceFilter = ref<'all' | 'unidentified' | 'independent'>('all')

const submitForm = reactive({
  team: '东侧清疏一班',
  inspector: '',
  photos: '',
  interrupt: false,
})

const caseEvidence = computed<ReviewEvidence[]>(() => selected.value?.evidence_items ?? [])

const filteredEvidence = computed<ReviewEvidence[]>(() => {
  if (evidenceFilter.value === 'unidentified') {
    return evidenceAll.value.filter((e) => !e.facility_identified)
  }
  if (evidenceFilter.value === 'independent') {
    return evidenceAll.value.filter((e) => e.status === '独立证据留存')
  }
  return evidenceAll.value
})

function text(row: EntryRow, field: string): string {
  const value = row[field]
  return value === undefined || value === null || value === '' ? '—' : String(value)
}

function evidenceCountOf(caseId: number): number {
  return evidenceAll.value.filter((e) => e.case_id === caseId).length
}

function canContinue(c: ReviewCase): boolean {
  return c.status === '回复中断' || c.status === '待接续确认'
}

function evidenceTagClass(status: string): string {
  if (status === '已确认' || status === '已关联复查') return 'tag-ok'
  if (status === '独立证据留存') return 'tag-info'
  if (status === '待辨认') return 'tag-warn'
  return 'tag-muted'
}

function isEarliestPhoto(r: ReviewCase['receipts'][number]): boolean {
  if (!selected.value || selected.value.id !== 1) return false
  const times = selected.value.receipts.map((x) => x.photo_taken_at || '')
  return r.photo_taken_at !== '' && r.photo_taken_at === times.filter(Boolean).sort()[0]
}

function isEarliestNetwork(r: ReviewCase['receipts'][number]): boolean {
  if (!selected.value || selected.value.id !== 1) return false
  const times = selected.value.receipts.map((x) => x.network_restored_at || '')
  return r.network_restored_at !== '' && r.network_restored_at === times.filter(Boolean).sort()[0]
}

async function loadAll(selectEast = false): Promise<void> {
  pageError.value = ''
  try {
    const [casePage, evidencePage, patrolPage] = await Promise.all([
      listReviewCases(),
      listReviewEvidence(),
      listPatrolTodos(),
    ])
    cases.value = casePage.items
    evidenceAll.value = evidencePage.items
    patrolRows.value = patrolPage.items
    if (selectEast && !selected.value) {
      const east = cases.value.find((c) => c.id === 1) ?? cases.value[0]
      if (east) await openCase(east.id, true)
    }
  } catch (error) {
    pageError.value = error instanceof Error ? error.message : '清疏复查数据读取失败'
  }
}

function applyRecoverResult(result: { ok: boolean; message: string; case?: ReviewCase }): void {
  recoverOk.value = result.ok
  recoverMessage.value = result.message
  if (result.ok && result.case) {
    selected.value = result.case
    if (result.case.transfer_no) credential.value = result.case.transfer_no
  }
  void refreshLists()
}

async function doRecover(payload?: ReviewRecoverPayload): Promise<void> {
  busy.value = true
  pageError.value = ''
  try {
    const body: ReviewRecoverPayload = payload ?? { credential: credential.value.trim() }
    const hasCredential = Object.values(body).some((value) => String(value ?? '').trim() !== '')
    if (!hasCredential) {
      recoverOk.value = false
      recoverMessage.value = '请输入原转办号、回执凭据或设施点位后再查回'
      return
    }
    const result = await recoverReview(body)
    applyRecoverResult(result)
  } catch (error) {
    recoverOk.value = false
    recoverMessage.value = error instanceof Error ? error.message : '查回请求失败'
  } finally {
    busy.value = false
  }
}

function quickRecover(value: string): void {
  credential.value = value
  void doRecover({ credential: value })
}

async function openCase(caseId: number, silent = false): Promise<void> {
  busy.value = true
  try {
    const result = await recoverReview({ case_id: caseId })
    if (result.ok && result.case) {
      selected.value = result.case
      credential.value = result.case.transfer_no
      if (!silent) {
        recoverOk.value = true
        recoverMessage.value = result.message
      }
    } else if (!silent) {
      recoverOk.value = false
      recoverMessage.value = result.message
    }
    await refreshLists()
  } catch (error) {
    if (!silent) {
      recoverOk.value = false
      recoverMessage.value = error instanceof Error ? error.message : '办理单打开失败'
    }
  } finally {
    busy.value = false
  }
}

async function continueCaseFromList(caseId: number): Promise<void> {
  busy.value = true
  continueMessage.value = ''
  try {
    const result = await continueReviewCase(caseId, '巡查员')
    continueOk.value = result.ok
    continueMessage.value = result.message
    if (result.ok && result.case) selected.value = result.case
    await refreshLists()
  } catch (error) {
    continueOk.value = false
    continueMessage.value = error instanceof Error ? error.message : '接续确认失败'
  } finally {
    busy.value = false
  }
}

async function continueSelected(): Promise<void> {
  if (!selected.value) return
  await continueCaseFromList(selected.value.id)
}

async function submitReceipt(): Promise<void> {
  if (!selected.value) {
    submitOk.value = false
    submitMessage.value = '请先查回或选择一张转办单'
    return
  }
  const team = submitForm.team.trim()
  if (!team) {
    submitOk.value = false
    submitMessage.value = '请填写班组名称'
    return
  }
  const idem = `ui-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
  lastSubmitIdem.value = idem
  const fileNames = submitForm.photos
    .split(/[,，]/)
    .map((s) => s.trim())
    .filter(Boolean)
  busy.value = true
  submitMessage.value = ''
  try {
    const result = await submitReview({
      case_id: selected.value.id,
      point_code: selected.value.point_code,
      route: selected.value.route,
      facility_code: selected.value.facility_code,
      facility_name: selected.value.facility_name,
      side: selected.value.side,
      location: selected.value.location,
      team,
      inspector: submitForm.inspector.trim(),
      idempotency_key: idem,
      interrupt_reply: submitForm.interrupt,
      evidence: fileNames.map((file_name) => ({ file_name, kind: '合格照片' })),
      note: submitForm.interrupt
        ? '工作台模拟：本次提交服务端已成功受理，回复途中中断。'
        : '工作台补传/提交的现场复查回执。',
    })
    submitOk.value = result.ok
    submitMessage.value = result.message
    if (result.ok && result.case) selected.value = result.case
    submitForm.photos = ''
    submitForm.interrupt = false
    await refreshLists()
  } catch (error) {
    submitOk.value = false
    submitMessage.value = error instanceof Error ? error.message : '回执提交失败'
  } finally {
    busy.value = false
  }
}

async function recoverAfterSubmit(): Promise<void> {
  if (!lastSubmitIdem.value) {
    submitOk.value = false
    submitMessage.value = '请先提交一张回执，再执行中断后查回'
    return
  }
  await doRecover({ idempotency_key: lastSubmitIdem.value })
}

async function resetDemo(): Promise<void> {
  busy.value = true
  pageError.value = ''
  try {
    await resetReviewDemo()
    selected.value = null
    recoverMessage.value = ''
    continueMessage.value = ''
    submitMessage.value = ''
    credential.value = 'J58东侧'
    evidenceFilter.value = 'all'
    await loadAll(true)
  } catch (error) {
    pageError.value = error instanceof Error ? error.message : '场景重置失败'
  } finally {
    busy.value = false
  }
}

async function refreshLists(): Promise<void> {
  try {
    const [casePage, evidencePage, patrolPage] = await Promise.all([
      listReviewCases(),
      listReviewEvidence(),
      listPatrolTodos(),
    ])
    cases.value = casePage.items
    evidenceAll.value = evidencePage.items
    patrolRows.value = patrolPage.items
    if (selected.value) {
      const fresh = casePage.items.find((c) => c.id === selected.value?.id)
      if (fresh && !selected.value.events.length) selected.value = fresh
    }
  } catch {
    // 列表刷新失败不阻断主流程，页脚/错误条会在下一次操作时暴露。
  }
}

onMounted(() => {
  void loadAll(true)
})
</script>

<style scoped>
.review-page { display: flex; flex-direction: column; gap: 16px; }
.page-error { margin: 0; }
.review-card {
  background: #fff;
  border: 1px solid var(--border, #cfdbd5);
  border-radius: 12px;
  padding: 18px 20px;
  box-shadow: 0 1px 2px rgb(16 24 40 / 4%);
}
.review-card h3 { margin: 0 0 14px; font-size: 17px; color: #192e27; }
.section-title { margin: 18px 0 10px; font-size: 15px; color: #344e40; }
.muted { color: var(--muted, #50665e); font-size: 12px; }
.mono { font-family: 'IBM Plex Mono', ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; }
.strong { font-weight: 700; }
.review-link { text-decoration: none; display: inline-flex; align-items: center; }

.recover-card { border-left: 4px solid #175849; }
.recover-form { display: flex; gap: 10px; flex-wrap: wrap; }
.recover-input {
  flex: 1 1 320px;
  min-height: 42px;
  border: 1px solid #9eafa4;
  border-radius: 8px;
  padding: 8px 12px;
  font: inherit;
}
.quick-row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 12px; }
.quick-label { font-size: 12px; color: var(--muted, #50665e); }
.chip-btn { min-height: 34px; padding: 4px 12px; font-size: 12.5px; border-radius: 999px; }
.btn-active { background: #175849; border-color: #175849; color: #fff; }
.recover-message { margin: 12px 0 0; padding: 10px 12px; border-radius: 8px; font-size: 13.5px; line-height: 1.6; }
.recover-message.is-ok, .action-message.is-ok { background: #e9f5ec; color: #176b3a; border: 1px solid #bfe3c8; }
.recover-message.is-err, .action-message.is-err { background: #fdeceb; color: #b42318; border: 1px solid #f3c2bd; }

.review-table { font-size: 13px; }
.review-table .row-selected { background: #f1f7f2; }
.row-unidentified { background: #fff8ec; }
.link-strong { font-weight: 700; }
.lead-text { color: #175849; font-weight: 700; }

.status-badge {
  display: inline-block;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  background: #eef2f0;
  color: #50665e;
  white-space: nowrap;
}
.status-badge.big { font-size: 14px; padding: 6px 14px; }
.status-badge[data-status='回复中断'] { background: #fdeceb; color: #b42318; }
.status-badge[data-status='待接续确认'] { background: #fff4e0; color: #9a5b06; }
.status-badge[data-status='已确认'] { background: #e9f5ec; color: #176b3a; }
.status-badge[data-status='待办理'] { background: #eef2f0; color: #50665e; }
.status-badge[data-status='未办理'] { background: #eef2f0; color: #50665e; }
.status-badge[data-status='凭据待辨认（不得先标完成）'] { background: #fff4e0; color: #9a5b06; }
.status-badge[data-status^='回复中断'] { background: #fdeceb; color: #b42318; }
.status-badge[data-status^='已查回'] { background: #fff4e0; color: #9a5b06; }

.detail-head { display: flex; justify-content: space-between; gap: 16px; align-items: flex-start; flex-wrap: wrap; }
.detail-title { margin: 0 0 6px; font-size: 20px; }
.transfer-line { margin: 0 0 4px; font-size: 15px; }
.detail-location { margin: 0; line-height: 1.7; }

.lead-banner {
  margin-top: 14px;
  padding: 14px 16px;
  border-radius: 10px;
  background: linear-gradient(135deg, #eef7f0, #e3f0e6);
  border: 1px solid #b9d8c2;
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 8px;
}
.lead-banner.confirmed { background: #e9f5ec; border-color: #9fcfae; }
.lead-banner-label { font-size: 14px; color: #344e40; }
.lead-team-name { font-size: 22px; color: #175849; letter-spacing: 0.02em; }
.rule-note { flex-basis: 100%; font-size: 12.5px; color: #50665e; line-height: 1.7; }
.lead-inline { color: #175849; font-weight: 700; }

.order-note {
  margin-top: 12px;
  padding: 10px 14px;
  border-radius: 8px;
  background: #f6f9f4;
  border-left: 4px solid #ab6e29;
  font-size: 13px;
  line-height: 1.8;
  color: #3d4a43;
}

.receipt-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 14px; }
.receipt-card {
  border: 1px solid var(--border, #cfdbd5);
  border-radius: 10px;
  padding: 14px;
  background: #fbfdfb;
}
.receipt-card.receipt-lead { border-color: #175849; border-width: 2px; background: #f4f9f5; }
.receipt-head { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 10px; }
.team-name { font-size: 15px; font-weight: 700; color: #192e27; }
.role-badge, .reply-badge, .tag {
  display: inline-block;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
}
.role-lead { background: #175849; color: #fff; }
.role-evidence { background: #e7eef0; color: #33515c; }
.reply-badge { background: #eef2f0; color: #50665e; }
.reply-badge[data-reply='中断'] { background: #fdeceb; color: #b42318; }
.reply-badge[data-reply='已接续确认'] { background: #e9f5ec; color: #176b3a; }
.reply-badge[data-reply='已送达'] { background: #e9f5ec; color: #176b3a; }
.receipt-meta, .evidence-meta { display: grid; grid-template-columns: 76px 1fr; gap: 4px 10px; margin: 0; font-size: 12.5px; }
.receipt-meta dt, .evidence-meta dt { color: var(--muted, #50665e); }
.receipt-meta dd, .evidence-meta dd { margin: 0; color: #1f2937; line-height: 1.5; }
.order-tag {
  display: inline-block;
  margin-left: 6px;
  padding: 0 7px;
  border-radius: 4px;
  background: #fff4e0;
  color: #9a5b06;
  font-size: 11px;
  font-weight: 600;
}
.order-tag.tag-network { background: #e3edfb; color: #1f4e9e; }
.photo-chip-row { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
.photo-chip {
  font-size: 12px;
  background: #fff;
  border: 1px dashed #9eafa4;
  border-radius: 6px;
  padding: 3px 8px;
  color: #344e40;
}
.receipt-note { margin: 10px 0 0; font-size: 12.5px; color: #50665e; line-height: 1.7; }

.evidence-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; }
.evidence-card { border: 1px solid var(--border, #cfdbd5); border-radius: 10px; padding: 12px; background: #fff; }
.evidence-card.evidence-independent { border-style: dashed; border-color: #5b8def; background: #f7faff; }
.evidence-head { display: flex; justify-content: space-between; gap: 8px; align-items: center; margin-bottom: 8px; }
.evidence-no { font-size: 12.5px; font-weight: 700; color: #192e27; }
.evidence-photo {
  display: flex;
  align-items: center;
  gap: 8px;
  border-radius: 8px;
  background: repeating-linear-gradient(45deg, #eef2f0, #eef2f0 8px, #e6ede8 8px, #e6ede8 16px);
  padding: 14px 10px;
  margin-bottom: 8px;
  font-size: 12px;
  color: #344e40;
  word-break: break-all;
}
.photo-icon { font-size: 22px; }
.evidence-remark { margin: 8px 0 0; font-size: 12px; color: #50665e; line-height: 1.6; }

.tag-ok { background: #e9f5ec; color: #176b3a; }
.tag-info { background: #e3edfb; color: #1f4e9e; }
.tag-warn { background: #fff4e0; color: #9a5b06; }
.tag-muted { background: #eef2f0; color: #50665e; }

.detail-actions { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; margin-top: 18px; }
.btn-large { min-height: 48px; font-size: 15px; padding: 10px 22px; }
.action-message { margin: 0; padding: 8px 12px; border-radius: 8px; font-size: 13px; line-height: 1.6; }

.submit-box { margin-top: 18px; border-top: 1px dashed var(--border, #cfdbd5); padding-top: 14px; }
.submit-box summary { cursor: pointer; font-size: 14px; font-weight: 700; color: #344e40; }
.submit-form { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin-top: 14px; }
.form-field { display: flex; flex-direction: column; gap: 4px; font-size: 12.5px; color: var(--muted, #50665e); }
.form-field-wide { grid-column: 1 / -1; }
.form-field input { min-height: 40px; border: 1px solid #9eafa4; border-radius: 6px; padding: 7px 10px; font: inherit; }
.form-check { grid-column: 1 / -1; display: flex; gap: 8px; align-items: flex-start; font-size: 13px; color: #3d4a43; }
.form-check input { margin-top: 3px; }
.submit-actions { grid-column: 1 / -1; display: flex; gap: 10px; flex-wrap: wrap; }
.submit-form .action-message { grid-column: 1 / -1; }

.timeline-block { margin-top: 20px; }
.event-timeline { list-style: none; margin: 0; padding: 0; border-left: 2px solid #cfdbd5; }
.event-timeline li { display: grid; grid-template-columns: 150px 110px 1fr; gap: 10px; padding: 7px 0 7px 16px; position: relative; font-size: 12.5px; line-height: 1.6; }
.event-timeline li::before { content: ''; position: absolute; left: -6px; top: 14px; width: 10px; height: 10px; border-radius: 50%; background: #175849; border: 2px solid #fff; box-shadow: 0 0 0 1px #175849; }
.event-timeline time { color: #50665e; }
.event-type { font-weight: 700; color: #175849; }
.event-text { color: #1f2937; }

.evidence-filter { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
.guard-note { margin: 12px 0 0; padding: 10px 14px; border-radius: 8px; background: #fff8ec; border: 1px solid #ecd9ae; color: #7a4d05; font-size: 13px; line-height: 1.7; }
.evidence-cell { min-width: 220px; max-width: 320px; font-size: 12px; line-height: 1.6; }
.patrol-actions { margin-top: 14px; }

@media (max-width: 720px) {
  .review-card { padding: 14px; }
  .event-timeline li { grid-template-columns: 1fr; gap: 2px; }
  .event-type { margin-top: 2px; }
  .recover-input { flex-basis: 100%; }
}
</style>
