<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { isSampleMode } from '../api/mode'
import {
  approveReview,
  fetchPendingReviews,
  fetchReviewDetail,
  isAdminAuthError,
  isReviewConflictError,
  isReviewUnavailableError,
  isSelfReviewError,
  rejectReview,
  type EmbeddingStatus,
  type ReviewApproveResult,
  type ReviewDetailResult,
  type ReviewMentorDto,
  type ReviewRejectResult,
} from '../api/review'
import type { MentorStatus } from '../api/types'
import { useAdminReviewToken } from '../auth/useAdminReviewToken'
import { useAuth } from '../auth/useAuth'

type DecisionReceipt =
  | { kind: 'approved'; id: number; name: string; embeddingStatus: EmbeddingStatus }
  | { kind: 'rejected'; id: number; name: string; reason: string }

const PAGE_SIZE = 20
const MAX_REASON_LENGTH = 500

const STATUS_LABELS: Record<MentorStatus, string> = {
  pending: '待审核',
  approved: '已通过（已公开）',
  rejected: '已驳回',
  withdrawn: '已下架',
}

const EMBEDDING_LABELS: Record<EmbeddingStatus, string> = {
  not_applicable: '未建索引',
  pending: '索引构建中',
  ready: '索引就绪',
  failed: '索引构建失败',
}

const DECISION_LABELS: Record<string, string> = {
  submit: '提交审核',
  approve: '审核通过',
  reject: '审核驳回',
  withdraw: '下架条目',
  restore: '恢复待审',
  resubmit: '修改重提',
}

const usingSample = isSampleMode()
const auth = useAuth()
const { token, hasToken, setToken, clearToken } = useAdminReviewToken()

const tokenInput = ref('')
const unlocking = ref(false)
const tokenError = ref('')

const queueItems = ref<ReviewMentorDto[]>([])
const queueTotal = ref(0)
const queuePage = ref(1)
const queueLoading = ref(false)
const queueError = ref('')

const selectedId = ref<number | null>(null)
const detail = ref<ReviewDetailResult | null>(null)
const detailLoading = ref(false)
const detailError = ref('')

const confirmApprove = ref(false)
const rejectReason = ref('')
const reasonError = ref('')
const actionPending = ref(false)
const actionError = ref('')
const conflictNotice = ref('')
const receipt = ref<DecisionReceipt | null>(null)

let queueController: AbortController | null = null
let detailController: AbortController | null = null
let actionController: AbortController | null = null

const totalPages = computed(() => Math.max(1, Math.ceil(queueTotal.value / PAGE_SIZE)))

const currentActorKey = computed(() => (auth.user.value?.id ? `user:${auth.user.value.id}` : ''))

const isSelfSubmission = computed(() => {
  if (!detail.value || !currentActorKey.value) return false
  return detail.value.item.created_by === currentActorKey.value
})

const trimmedReasonLength = computed(() => rejectReason.value.trim().length)

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError'
}

function isSelfItem(item: ReviewMentorDto): boolean {
  return Boolean(currentActorKey.value && item.created_by === currentActorKey.value)
}

function isSafeHttpUrl(raw?: string | null): boolean {
  if (!raw) return false
  try {
    const parsed = new URL(raw)
    return parsed.protocol === 'http:' || parsed.protocol === 'https:'
  } catch {
    return false
  }
}

function formatTime(raw?: string | null): string {
  if (!raw) return '—'
  const date = new Date(raw)
  if (Number.isNaN(date.getTime())) return raw
  return date.toLocaleString('zh-CN', { hour12: false })
}

function resetWorkspaceState(): void {
  queueController?.abort()
  detailController?.abort()
  actionController?.abort()
  queueController = null
  detailController = null
  actionController = null

  queueItems.value = []
  queueTotal.value = 0
  queuePage.value = 1
  queueLoading.value = false
  queueError.value = ''

  selectedId.value = null
  detail.value = null
  detailLoading.value = false
  detailError.value = ''

  confirmApprove.value = false
  rejectReason.value = ''
  reasonError.value = ''
  actionPending.value = false
  actionError.value = ''
  conflictNotice.value = ''
  receipt.value = null
}

watch(hasToken, (active) => {
  if (!active) {
    resetWorkspaceState()
  }
})

function handleInvalidAdminToken(message = '无审核权限，请确认管理员凭证是否正确'): void {
  clearToken()
  resetWorkspaceState()
  tokenError.value = message
}

async function loadQueue(page = queuePage.value, options: { autoSelectFirst?: boolean } = {}): Promise<void> {
  if (!token.value) return
  queueController?.abort()
  const controller = new AbortController()
  queueController = controller
  queueLoading.value = true
  queueError.value = ''

  try {
    const result = await fetchPendingReviews(token.value, page, PAGE_SIZE, controller.signal)
    if (controller.signal.aborted) return

    queueItems.value = result.items
    queueTotal.value = result.total
    queuePage.value = result.page

    if (options.autoSelectFirst) {
      if (result.items.length > 0) {
        await selectItem(result.items[0].id)
      } else {
        selectedId.value = null
        detail.value = null
        detailError.value = ''
      }
    }
  } catch (error) {
    if (isAbortError(error) || controller.signal.aborted) return
    if (isAdminAuthError(error)) {
      handleInvalidAdminToken(error instanceof Error ? error.message : undefined)
      return
    }
    queueError.value = error instanceof Error ? error.message : '加载待审队列失败，请稍后重试'
  } finally {
    if (queueController === controller) {
      queueController = null
      queueLoading.value = false
    }
  }
}

async function loadDetail(mentorId: number, options: { keepFeedback?: boolean } = {}): Promise<boolean> {
  if (!token.value) return false
  detailController?.abort()
  const controller = new AbortController()
  detailController = controller
  detailLoading.value = true
  detailError.value = ''
  if (!options.keepFeedback) {
    confirmApprove.value = false
    rejectReason.value = ''
    reasonError.value = ''
    actionError.value = ''
    conflictNotice.value = ''
    receipt.value = null
  }

  try {
    const data = await fetchReviewDetail(token.value, mentorId, controller.signal)
    if (controller.signal.aborted) return false
    detail.value = data
    return true
  } catch (error) {
    if (isAbortError(error) || controller.signal.aborted) return false
    if (isAdminAuthError(error)) {
      handleInvalidAdminToken(error instanceof Error ? error.message : undefined)
      return false
    }
    detailError.value = error instanceof Error ? error.message : '加载条目详情失败，请稍后重试'
    return false
  } finally {
    if (detailController === controller) {
      detailController = null
      detailLoading.value = false
    }
  }
}

async function selectItem(mentorId: number): Promise<void> {
  selectedId.value = mentorId
  await loadDetail(mentorId)
}

async function unlockWorkspace(): Promise<void> {
  if (unlocking.value) return
  tokenError.value = ''
  const candidate = tokenInput.value.trim()
  if (!candidate) {
    tokenError.value = '请输入管理员凭证'
    return
  }

  unlocking.value = true
  try {
    const firstPage = await fetchPendingReviews(candidate, 1, PAGE_SIZE)
    if (!setToken(candidate)) {
      tokenError.value = '当前登录状态无效，请重新登录后再试'
      return
    }
    tokenInput.value = ''
    queueItems.value = firstPage.items
    queueTotal.value = firstPage.total
    queuePage.value = firstPage.page
    queueError.value = ''

    if (firstPage.items.length > 0) {
      await selectItem(firstPage.items[0].id)
    } else {
      selectedId.value = null
      detail.value = null
    }
  } catch (error) {
    if (isAbortError(error)) return
    if (isAdminAuthError(error)) {
      tokenError.value = error instanceof Error ? error.message : '无审核权限，请确认管理员凭证是否正确'
    } else if (isReviewUnavailableError(error)) {
      tokenError.value = error instanceof Error ? error.message : '审核服务暂时不可用'
    } else {
      tokenError.value = error instanceof Error ? error.message : '校验管理员凭证失败，请稍后重试'
    }
  } finally {
    unlocking.value = false
  }
}

function lockWorkspace(): void {
  clearToken()
  resetWorkspaceState()
  tokenError.value = ''
  tokenInput.value = ''
}

function handleQueueRefresh(): void {
  void loadQueue(queuePage.value, { autoSelectFirst: selectedId.value === null && receipt.value === null })
}

function goToPage(nextPage: number): void {
  if (nextPage < 1 || nextPage > totalPages.value || queueLoading.value) return
  void loadQueue(nextPage, { autoSelectFirst: false })
}

function startApproveConfirmation(): void {
  if (!detail.value || isSelfSubmission.value || actionPending.value) return
  actionError.value = ''
  conflictNotice.value = ''
  confirmApprove.value = true
}

function cancelApproveConfirmation(): void {
  confirmApprove.value = false
}

async function handleDecisionFailure(mentorId: number, error: unknown): Promise<void> {
  if (isReviewConflictError(error)) {
    confirmApprove.value = false
    conflictNotice.value = '条目状态或版本已变更，已自动刷新最新详情与待审队列。'
    await Promise.all([
      loadDetail(mentorId, { keepFeedback: true }),
      loadQueue(queuePage.value, { autoSelectFirst: false }),
    ])
    return
  }

  // 区分本人限制 403 与无权限 403：本人限制不能清空内存管理员凭证。
  if (isSelfReviewError(error)) {
    confirmApprove.value = false
    actionError.value = error instanceof Error ? error.message : '不能审核本人提交的资料'
    return
  }

  if (isAdminAuthError(error)) {
    handleInvalidAdminToken(error instanceof Error ? error.message : undefined)
    return
  }

  actionError.value = error instanceof Error ? error.message : '审核提交失败，请稍后重试'
}

async function submitApprove(): Promise<void> {
  const currentDetail = detail.value
  if (!currentDetail || !token.value || actionPending.value || isSelfSubmission.value) return

  const mentorId = currentDetail.item.id
  const mentorName = currentDetail.item.name
  const expectedUpdatedAt = currentDetail.item.updated_at

  actionController?.abort()
  const controller = new AbortController()
  actionController = controller
  actionPending.value = true
  actionError.value = ''
  conflictNotice.value = ''

  try {
    const result: ReviewApproveResult = await approveReview(
      token.value,
      mentorId,
      expectedUpdatedAt,
      controller.signal,
    )
    if (controller.signal.aborted) return

    confirmApprove.value = false
    receipt.value = {
      kind: 'approved',
      id: result.id,
      name: mentorName,
      embeddingStatus: result.embedding_status,
    }

    const [detailRefreshed] = await Promise.all([
      loadDetail(mentorId, { keepFeedback: true }),
      loadQueue(queuePage.value, { autoSelectFirst: false }),
    ])
    if (!detailRefreshed && detail.value && detail.value.item.id === mentorId) {
      detail.value = {
        ...detail.value,
        item: {
          ...detail.value.item,
          status: result.status,
          embedding_status: result.embedding_status,
        },
      }
    }
  } catch (error) {
    if (isAbortError(error) || controller.signal.aborted) return
    await handleDecisionFailure(mentorId, error)
  } finally {
    if (actionController === controller) {
      actionController = null
      actionPending.value = false
    }
  }
}

async function submitReject(): Promise<void> {
  const currentDetail = detail.value
  if (!currentDetail || !token.value || actionPending.value || isSelfSubmission.value) return

  reasonError.value = ''
  actionError.value = ''
  conflictNotice.value = ''

  const trimmed = rejectReason.value.trim()
  if (!trimmed) {
    reasonError.value = '请填写驳回理由（必填，1–500 字）'
    return
  }
  if (trimmed.length > MAX_REASON_LENGTH) {
    reasonError.value = `驳回理由不得超过 ${MAX_REASON_LENGTH} 字`
    return
  }

  const mentorId = currentDetail.item.id
  const mentorName = currentDetail.item.name
  const expectedUpdatedAt = currentDetail.item.updated_at

  actionController?.abort()
  const controller = new AbortController()
  actionController = controller
  actionPending.value = true

  try {
    const result: ReviewRejectResult = await rejectReview(
      token.value,
      mentorId,
      trimmed,
      expectedUpdatedAt,
      controller.signal,
    )
    if (controller.signal.aborted) return

    rejectReason.value = ''
    confirmApprove.value = false
    receipt.value = {
      kind: 'rejected',
      id: result.id,
      name: mentorName,
      reason: result.reason || trimmed,
    }

    const [detailRefreshed] = await Promise.all([
      loadDetail(mentorId, { keepFeedback: true }),
      loadQueue(queuePage.value, { autoSelectFirst: false }),
    ])
    if (!detailRefreshed && detail.value && detail.value.item.id === mentorId) {
      detail.value = {
        ...detail.value,
        item: {
          ...detail.value.item,
          status: result.status,
          embedding_status: 'not_applicable',
        },
      }
    }
  } catch (error) {
    if (isAbortError(error) || controller.signal.aborted) return
    await handleDecisionFailure(mentorId, error)
  } finally {
    if (actionController === controller) {
      actionController = null
      actionPending.value = false
    }
  }
}

onMounted(() => {
  if (!usingSample && hasToken.value) {
    void loadQueue(1, { autoSelectFirst: true })
  }
})

onUnmounted(() => {
  queueController?.abort()
  detailController?.abort()
  actionController?.abort()
  queueController = null
  detailController = null
  actionController = null
})
</script>

<template>
  <section class="admin-review-page">
    <div v-if="usingSample" class="panel notice-panel" role="status">
      <h1>管理员审核后台</h1>
      <p>当前为离线样例模式，不支持管理审核操作；请连接真实后端并配置管理员凭证后访问。</p>
      <RouterLink class="secondary-link" to="/mentors">返回导师库</RouterLink>
    </div>

    <div v-else-if="!hasToken" class="panel unlock-panel">
      <h1>管理员审核后台</h1>
      <p class="description">
        请输入管理员凭证（<code>X-Admin-Token</code>）以解锁待审队列。凭证仅保存在当前页面内存中，页面刷新、退出登录、切换账号或手动锁定后立即清空。
      </p>

      <form class="unlock-form" @submit.prevent="unlockWorkspace">
        <label class="field-label" for="admin-token">管理员凭证</label>
        <input
          id="admin-token"
          v-model="tokenInput"
          type="password"
          autocomplete="off"
          placeholder="请输入 X-Admin-Token"
          :disabled="unlocking"
        />

        <div v-if="tokenError" class="alert alert--error" role="alert">
          {{ tokenError }}
        </div>

        <div class="unlock-actions">
          <button type="submit" class="btn-primary" :disabled="unlocking">
            {{ unlocking ? '正在验证…' : '验证并进入审核后台' }}
          </button>
        </div>
      </form>
    </div>

    <template v-else>
      <header class="workspace-header">
        <div>
          <h1>管理员审核后台</h1>
          <p class="description">
            当前审核人：<strong>{{ auth.user.value?.email ?? '已登录管理员' }}</strong>
            <span class="header-sep">·</span>
            待审条目：<strong>{{ queueTotal }}</strong> 条
          </p>
        </div>
        <div class="workspace-actions">
          <button
            type="button"
            class="btn-secondary"
            :disabled="queueLoading"
            @click="handleQueueRefresh"
          >
            {{ queueLoading ? '刷新中…' : '刷新队列' }}
          </button>
          <button type="button" class="btn-secondary" @click="lockWorkspace">
            锁定凭证
          </button>
        </div>
      </header>

      <div class="review-layout">
        <aside class="panel queue-pane" aria-label="待审队列">
          <div class="pane-header">
            <h2>待审队列</h2>
            <span class="count-pill">{{ queueTotal }}</span>
          </div>

          <div v-if="queueError" class="alert alert--error" role="alert">
            {{ queueError }}
          </div>

          <div v-else-if="queueLoading && queueItems.length === 0" class="muted-state" role="status">
            正在加载待审队列…
          </div>

          <div v-else-if="queueItems.length === 0" class="muted-state" role="status">
            当前没有待审核的导师条目。
          </div>

          <ul v-else class="queue-list">
            <li v-for="item in queueItems" :key="item.id">
              <button
                type="button"
                class="queue-item"
                :class="{ 'is-selected': selectedId === item.id }"
                @click="selectItem(item.id)"
              >
                <div class="queue-item-top">
                  <strong>{{ item.name }}</strong>
                  <span v-if="isSelfItem(item)" class="badge badge--self">本人提交</span>
                </div>
                <div class="queue-item-meta">
                  <span>{{ item.college }}</span>
                  <span>·</span>
                  <span>{{ item.title }}</span>
                </div>
                <div class="queue-item-time">
                  #{{ item.id }} · {{ formatTime(item.created_at) }}
                </div>
              </button>
            </li>
          </ul>

          <div v-if="queueTotal > PAGE_SIZE || queuePage > 1" class="pagination">
            <button
              type="button"
              class="btn-secondary btn-sm"
              :disabled="queuePage <= 1 || queueLoading"
              @click="goToPage(queuePage - 1)"
            >
              上一页
            </button>
            <span class="page-indicator">第 {{ queuePage }} / {{ totalPages }} 页</span>
            <button
              type="button"
              class="btn-secondary btn-sm"
              :disabled="queuePage >= totalPages || queueLoading"
              @click="goToPage(queuePage + 1)"
            >
              下一页
            </button>
          </div>
        </aside>

        <section class="panel detail-pane" aria-label="审核详情与操作">
          <div v-if="detailLoading && !detail" class="muted-state" role="status">
            正在加载条目详情…
          </div>

          <div v-else-if="detailError && !detail" class="alert alert--error" role="alert">
            {{ detailError }}
          </div>

          <div v-else-if="!detail" class="muted-state">
            请从左侧待审队列中选择一位导师进行核验与审核。
          </div>

          <template v-else>
            <div
              v-if="receipt && receipt.id === detail.item.id"
              class="alert"
              :class="
                receipt.kind === 'approved' && receipt.embeddingStatus === 'failed'
                  ? 'alert--warning'
                  : 'alert--success'
              "
              :role="receipt.kind === 'approved' && receipt.embeddingStatus === 'failed' ? 'alert' : 'status'"
            >
              <template v-if="receipt.kind === 'approved'">
                <strong v-if="receipt.embeddingStatus === 'failed'">
                  「{{ receipt.name }}」已审核通过并公开展示，但向量索引构建失败（embedding_status: failed），暂可能无法被 RAG 语义检索召回。
                </strong>
                <strong v-else-if="receipt.embeddingStatus === 'pending'">
                  「{{ receipt.name }}」已审核通过并公开展示，向量索引正在构建中（embedding_status: pending）。
                </strong>
                <strong v-else>
                  「{{ receipt.name }}」已审核通过并公开展示，向量索引已就绪。
                </strong>
                <RouterLink class="receipt-link" :to="`/mentors/${receipt.id}`">
                  查看公开导师页
                </RouterLink>
              </template>
              <template v-else>
                <strong>「{{ receipt.name }}」已驳回。</strong>
                <span>驳回理由：{{ receipt.reason }}</span>
              </template>
            </div>

            <div v-if="detailError" class="alert alert--error" role="alert">
              {{ detailError }}
            </div>

            <div class="detail-header">
              <div>
                <p class="detail-eyebrow">条目 #{{ detail.item.id }} · {{ detail.item.college }}</p>
                <h2>
                  {{ detail.item.name }}
                  <span class="detail-title-sub">{{ detail.item.title }}</span>
                </h2>
              </div>
              <div class="detail-badges">
                <span class="badge" :class="`badge--status-${detail.item.status}`">
                  {{ STATUS_LABELS[detail.item.status] }}
                </span>
                <span class="badge" :class="`badge--embedding-${detail.item.embedding_status}`">
                  {{ EMBEDDING_LABELS[detail.item.embedding_status] }}
                </span>
                <span v-if="isSelfSubmission" class="badge badge--self">本人提交</span>
              </div>
            </div>

            <dl class="meta-grid">
              <div>
                <dt>专业</dt>
                <dd>{{ detail.item.major || '—' }}</dd>
              </div>
              <div>
                <dt>提交者标识</dt>
                <dd><code>{{ detail.item.created_by }}</code></dd>
              </div>
              <div>
                <dt>提交时间</dt>
                <dd>{{ formatTime(detail.item.created_at) }}</dd>
              </div>
              <div>
                <dt>最后更新时间</dt>
                <dd>{{ formatTime(detail.item.updated_at) }}</dd>
              </div>
            </dl>

            <div class="detail-section">
              <h3>研究方向</h3>
              <div v-if="detail.item.research_directions?.length" class="chip-list">
                <span v-for="dir in detail.item.research_directions" :key="dir" class="chip">
                  {{ dir }}
                </span>
              </div>
              <p v-else class="muted-inline">未填写</p>
            </div>

            <div class="detail-section">
              <h3>课题内容</h3>
              <ul v-if="detail.item.topics?.length" class="plain-list">
                <li v-for="topic in detail.item.topics" :key="topic">{{ topic }}</li>
              </ul>
              <p v-else class="muted-inline">未填写</p>
            </div>

            <div class="detail-section">
              <h3>标签</h3>
              <div v-if="detail.item.tags?.length" class="chip-list">
                <span v-for="tag in detail.item.tags" :key="tag" class="chip">
                  {{ tag }}
                </span>
              </div>
              <p v-else class="muted-inline">未填写</p>
            </div>

            <div class="detail-section">
              <h3>导师 / 课题组简介</h3>
              <p class="bio-text">{{ detail.item.description || '未填写' }}</p>
            </div>

            <div class="detail-section">
              <h3>来源与公开链接核验</h3>
              <dl class="link-list">
                <div>
                  <dt>来源链接（source_url）</dt>
                  <dd>
                    <a
                      v-if="isSafeHttpUrl(detail.item.source_url)"
                      :href="detail.item.source_url"
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {{ detail.item.source_url }}
                    </a>
                    <span v-else>{{ detail.item.source_url || '未提供' }}</span>
                  </dd>
                </div>
                <div>
                  <dt>学术主页（homepage_url）</dt>
                  <dd>
                    <a
                      v-if="isSafeHttpUrl(detail.item.homepage_url)"
                      :href="detail.item.homepage_url"
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {{ detail.item.homepage_url }}
                    </a>
                    <span v-else>{{ detail.item.homepage_url || '未提供' }}</span>
                  </dd>
                </div>
                <div>
                  <dt>代表性论文（papers）</dt>
                  <dd>
                    <ul v-if="detail.item.papers?.length" class="plain-list">
                      <li v-for="(paper, index) in detail.item.papers" :key="`${paper.title}-${index}`">
                        <span>{{ paper.title }}</span>
                        <template v-if="paper.url">
                          <span> — </span>
                          <a
                            v-if="isSafeHttpUrl(paper.url)"
                            :href="paper.url"
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            {{ paper.url }}
                          </a>
                          <span v-else>{{ paper.url }}</span>
                        </template>
                      </li>
                    </ul>
                    <span v-else class="muted-inline">未提供</span>
                  </dd>
                </div>
              </dl>
            </div>

            <div class="detail-section">
              <h3>审核记录（{{ detail.review_records.length }}）</h3>
              <ol v-if="detail.review_records.length" class="record-list">
                <li v-for="record in detail.review_records" :key="record.id" class="record-item">
                  <div class="record-top">
                    <strong>{{ DECISION_LABELS[record.decision] ?? record.decision }}</strong>
                    <span class="record-transition">
                      {{ record.previous_status ?? '无' }} → {{ record.new_status }}
                    </span>
                    <span class="record-time">{{ formatTime(record.created_at) }}</span>
                  </div>
                  <div class="record-meta">
                    操作者：<code>{{ record.reviewer }}</code>
                  </div>
                  <p v-if="record.reason" class="record-reason">
                    理由：{{ record.reason }}
                  </p>
                </li>
              </ol>
              <p v-else class="muted-inline">暂无审核记录</p>
            </div>

            <div v-if="detail.item.status === 'pending'" class="action-panel">
              <h3>审核决定</h3>

              <div v-if="conflictNotice" class="alert alert--warning" role="alert">
                {{ conflictNotice }}
              </div>

              <div v-if="actionError" class="alert alert--error" role="alert">
                {{ actionError }}
              </div>

              <div v-if="isSelfSubmission" class="alert alert--info" role="status">
                不能审核本人提交的资料；如需核验，请交由其他管理员处理。
              </div>

              <div class="approve-box">
                <div v-if="!confirmApprove" class="approve-trigger">
                  <button
                    type="button"
                    class="btn-primary"
                    :disabled="isSelfSubmission || actionPending"
                    @click="startApproveConfirmation"
                  >
                    通过并发布
                  </button>
                  <span class="action-hint">通过后条目将立即公开，并触发向量索引构建。</span>
                </div>

                <div v-else class="confirm-box" role="region" aria-label="确认审核通过">
                  <p>确认通过「{{ detail.item.name }}」并立即公开？</p>
                  <div class="confirm-actions">
                    <button
                      type="button"
                      class="btn-primary"
                      :disabled="actionPending"
                      @click="submitApprove"
                    >
                      {{ actionPending ? '提交中…' : '确认通过' }}
                    </button>
                    <button
                      type="button"
                      class="btn-secondary"
                      :disabled="actionPending"
                      @click="cancelApproveConfirmation"
                    >
                      取消
                    </button>
                  </div>
                </div>
              </div>

              <div class="reject-box">
                <label class="field-label" for="reject-reason">
                  驳回理由（必填，1–500 字）
                </label>
                <textarea
                  id="reject-reason"
                  v-model="rejectReason"
                  rows="3"
                  maxlength="500"
                  placeholder="请说明需修改或补充的具体原因，例如：缺少有效来源链接、研究方向与官网不符"
                  :disabled="isSelfSubmission || actionPending"
                  @input="reasonError = ''"
                />
                <div class="reject-footer">
                  <span class="char-counter">{{ trimmedReasonLength }} / {{ MAX_REASON_LENGTH }}</span>
                  <button
                    type="button"
                    class="btn-danger"
                    :disabled="isSelfSubmission || actionPending"
                    @click="submitReject"
                  >
                    {{ actionPending ? '提交中…' : '驳回条目' }}
                  </button>
                </div>
                <div v-if="reasonError" class="alert alert--error" role="alert">
                  {{ reasonError }}
                </div>
              </div>
            </div>
          </template>
        </section>
      </div>
    </template>
  </section>
</template>

<style scoped>
.admin-review-page {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.panel {
  background: #fff;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  padding: 24px;
}

.notice-panel,
.unlock-panel {
  max-width: 560px;
}

.unlock-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.field-label {
  display: block;
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text);
}

input[type='password'],
textarea {
  width: 100%;
  border: 1px solid var(--color-border);
  border-radius: 4px;
  padding: 10px 12px;
  font: inherit;
  color: var(--color-text);
  background: #fff;
}

input[type='password']:focus-visible,
textarea:focus-visible,
button:focus-visible {
  outline: 2px solid var(--color-accent);
  outline-offset: 2px;
}

.unlock-actions {
  display: flex;
  gap: 12px;
  margin-top: 4px;
}

.workspace-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.workspace-header .description {
  margin-bottom: 0;
}

.header-sep {
  margin: 0 8px;
  color: var(--color-text-secondary);
}

.workspace-actions {
  display: flex;
  gap: 10px;
}

.review-layout {
  display: grid;
  grid-template-columns: 320px minmax(0, 1fr);
  gap: 20px;
  align-items: start;
}

.queue-pane {
  padding: 16px;
}

.pane-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--color-border);
  margin-bottom: 12px;
}

.pane-header h2 {
  margin: 0;
  font-size: 16px;
}

.count-pill {
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--color-background-blue);
  color: var(--color-text);
  font-size: 12px;
  font-weight: 600;
}

.queue-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.queue-item {
  width: 100%;
  text-align: left;
  padding: 12px;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  background: #fff;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 4px;
  color: var(--color-text);
}

.queue-item:hover {
  border-color: var(--color-accent);
  background: #fcf7f7;
}

.queue-item.is-selected {
  border-color: var(--color-primary);
  background: var(--color-background-accent);
}

.queue-item-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.queue-item-meta,
.queue-item-time {
  font-size: 12px;
  color: var(--color-text-secondary);
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.pagination {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--color-border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.page-indicator {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.detail-pane {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.detail-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--color-border);
  flex-wrap: wrap;
}

.detail-eyebrow {
  margin: 0 0 4px;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.detail-header h2 {
  margin: 0;
  font-size: 22px;
}

.detail-title-sub {
  margin-left: 10px;
  font-size: 14px;
  font-weight: 400;
  color: var(--color-text-secondary);
}

.detail-badges {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.badge {
  display: inline-flex;
  align-items: center;
  padding: 3px 9px;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 500;
  background: var(--color-background-blue);
  color: #374151;
}

.badge--self {
  background: #fef3c7;
  color: #92400e;
}

.badge--status-approved {
  background: #dcfce7;
  color: #166534;
}

.badge--status-rejected {
  background: #fee2e2;
  color: #991b1b;
}

.badge--embedding-ready {
  background: #dcfce7;
  color: #166534;
}

.badge--embedding-failed {
  background: #fee2e2;
  color: #991b1b;
}

.badge--embedding-pending {
  background: #fef3c7;
  color: #92400e;
}

.meta-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px 16px;
  margin: 0;
  padding: 14px;
  background: var(--color-background);
  border-radius: 6px;
}

.meta-grid dt,
.link-list dt {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.meta-grid dd,
.link-list dd {
  margin: 4px 0 0;
  word-break: break-word;
}

.detail-section h3,
.action-panel h3 {
  margin: 0 0 10px;
  font-size: 15px;
}

.chip-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.chip {
  padding: 4px 10px;
  border-radius: 4px;
  background: var(--color-background-blue);
  color: #334155;
  font-size: 12px;
}

.plain-list {
  margin: 0;
  padding-left: 20px;
}

.plain-list li {
  margin-bottom: 4px;
}

.bio-text {
  margin: 0;
  white-space: pre-wrap;
  line-height: 1.7;
}

.link-list {
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.record-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.record-item {
  padding: 10px 12px;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  background: var(--color-background);
}

.record-top {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.record-transition,
.record-time,
.record-meta {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.record-time {
  margin-left: auto;
}

.record-reason {
  margin: 6px 0 0;
  font-size: 13px;
}

.action-panel {
  border-top: 1px solid var(--color-border);
  padding-top: 20px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.approve-trigger {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.action-hint {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.confirm-box {
  padding: 14px;
  border: 1px solid #eacdce;
  background: var(--color-background-accent);
  border-radius: 6px;
}

.confirm-box p {
  margin: 0 0 10px;
  font-weight: 500;
}

.confirm-actions {
  display: flex;
  gap: 10px;
}

.reject-box {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.reject-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.char-counter {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.alert {
  padding: 12px 14px;
  border-radius: 6px;
  font-size: 13px;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.alert--error {
  background: #fef2f2;
  border: 1px solid #fecaca;
  color: #991b1b;
}

.alert--warning {
  background: #fffbeb;
  border: 1px solid #fde68a;
  color: #92400e;
}

.alert--success {
  background: #f0fdf4;
  border: 1px solid #bbf7d0;
  color: #166534;
}

.alert--info {
  background: var(--color-background-blue);
  border: 1px solid var(--color-border);
  color: var(--color-text);
}

.receipt-link {
  margin-left: auto;
  font-weight: 600;
}

.muted-state {
  padding: 28px 12px;
  text-align: center;
  color: var(--color-text-secondary);
}

.muted-inline {
  margin: 0;
  color: var(--color-text-secondary);
  font-size: 13px;
}

.btn-primary,
.btn-secondary,
.btn-danger {
  border-radius: 4px;
  padding: 8px 16px;
  cursor: pointer;
  border: 1px solid transparent;
}

.btn-primary {
  background: var(--color-primary);
  color: #fff;
}

.btn-primary:hover:not(:disabled) {
  background: var(--color-accent);
}

.btn-secondary {
  background: #fff;
  border-color: var(--color-border);
  color: var(--color-text);
}

.btn-secondary:hover:not(:disabled) {
  border-color: var(--color-accent);
  color: var(--color-primary);
}

.btn-danger {
  background: #fff;
  border-color: #ef4444;
  color: #b91c1c;
}

.btn-danger:hover:not(:disabled) {
  background: #fef2f2;
}

.btn-sm {
  padding: 5px 10px;
  font-size: 12px;
}

button:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

@media (max-width: 959px) {
  .review-layout {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
