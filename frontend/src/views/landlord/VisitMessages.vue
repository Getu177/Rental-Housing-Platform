<!-- 公寓管理方的看房咨询工作台，独立记录阅读和线下跟进进度 -->
<template>
  <section class="visits" aria-labelledby="visits-title">
    <header class="heading">
      <h1 id="visits-title">看房咨询</h1>
      <el-button :icon="Refresh" :loading="loading" :disabled="busyId !== null" @click="load">刷新</el-button>
    </header>
    <p class="intro">记录联系和约看进度。标记已读不会改变跟进状态。</p>

    <div v-if="loadError" class="empty" role="alert">
      <strong>{{ loadError }}</strong>
      <el-button @click="load">重新加载</el-button>
    </div>
    <div v-else-if="loading" class="empty" role="status">正在加载看房咨询…</div>
    <div v-else-if="!messages.length" class="empty" role="status">
      <strong>暂无看房咨询</strong>
      <span>学生在所管公寓提交申请后，会显示在这里。</span>
    </div>

    <template v-else>
      <nav class="counts" aria-label="按跟进状态筛选">
        <button v-for="item in counts" :key="item.key" type="button"
          :aria-pressed="selectedStatus === item.key" :data-status="item.key"
          @click="selectedStatus = item.key">
          <span>{{ item.label }}</span><strong>{{ item.count }}</strong>
        </button>
      </nav>
      <div class="filters">
        <el-input v-model="keyword" :prefix-icon="Search" clearable placeholder="搜索编号、电话、公寓、留言或备注" aria-label="搜索咨询" />
        <select v-model="apartmentId" aria-label="意向公寓">
          <option :value="null">全部公寓</option>
          <option v-for="[id, name] in apartments" :key="id" :value="id">{{ name }}</option>
        </select>
        <select v-model="readFilter" aria-label="阅读状态">
          <option value="all">全部阅读状态</option>
          <option value="unread">未读</option>
          <option value="read">已读</option>
        </select>
      </div>
      <div class="results">
        <span role="status">显示 {{ visible.length }} 条咨询，其中 {{ unread }} 条未读</span>
        <button v-if="hasFilters" class="link" type="button" @click="resetFilters">清空筛选</button>
      </div>
      <div v-if="!visible.length" class="empty">没有符合筛选条件的咨询</div>
      <article v-for="row in visible" :key="row.id" class="entry" :data-visit="row.id">
        <div class="contact">
          <span class="read" :class="{ unread: !row.is_read }">{{ row.is_read ? '已读' : '未读' }} · 咨询 #{{ row.id }}</span>
          <a :href="'tel:' + row.guest_phone">{{ row.guest_phone }}</a>
          <time :datetime="row.created_at">{{ formatTime(row.created_at) }} 提交</time>
        </div>
        <div class="details">
          <h2>{{ apartmentName(row) }} <span>{{ unitName(row) }}</span></h2>
          <p class="request">{{ requestText(row) }}</p>
          <p class="message"><b>学生留言</b>{{ row.guest_message || '未填写' }}</p>
          <p v-if="row.follow_up_note" class="note"><b>内部备注</b>{{ row.follow_up_note }}</p>
          <time v-if="row.updated_at && row.updated_at !== row.created_at" :datetime="row.updated_at">
            更新于 {{ formatTime(row.updated_at) }}
          </time>
        </div>
        <div class="actions">
          <span class="status" :class="row.follow_up_status">{{ labels[row.follow_up_status] }}</span>
          <button type="button" class="edit" :disabled="busyId !== null" @click="edit(row)">记录跟进</button>
          <button v-if="!row.is_read" class="link mark" type="button" :disabled="busyId !== null" @click="markRead(row)">
            {{ busyId === row.id ? '更新中…' : '标记已读' }}
          </button>
        </div>
        <p v-if="readError === row.id" class="error" role="alert">标记已读失败，请重试。</p>
      </article>
    </template>

    <el-dialog v-model="editing" title="记录跟进" width="min(480px, calc(100% - 24px))"
      append-to-body align-center :close-on-click-modal="false" :close-on-press-escape="!saving" :show-close="!saving">
      <form v-if="current" class="editor" @submit.prevent="save">
        <div class="context">
          <strong>{{ current.guest_phone }} · {{ apartmentName(current) }}</strong>
          <span>{{ unitName(current) }} · {{ requestText(current) }}</span>
          <p v-if="current.guest_message">{{ current.guest_message }}</p>
        </div>
        <fieldset>
          <legend>跟进状态</legend>
          <div class="choices">
            <label v-for="(label, key) in labels" :key="key" :class="{ chosen: draftStatus === key }">
              <input v-model="draftStatus" type="radio" name="visit-status" :value="key" :disabled="saving" />
              {{ label }}
            </label>
          </div>
        </fieldset>
        <label for="visit-note">内部备注</label>
        <textarea id="visit-note" v-model="draftNote" rows="4" maxlength="500" :disabled="saving"
          placeholder="例如，学生希望周六视频看房，周五下午再确认时间" />
        <div class="hint"><span>仅供内部跟进，保存不会向学生发消息。</span><span>{{ draftNote.length }}/500</span></div>
        <p v-if="saveError" class="error" role="alert">{{ saveError }}</p>
        <div class="editor-actions">
          <el-button :disabled="saving" @click="editing = false">取消</el-button>
          <el-button type="primary" native-type="submit" :loading="saving">保存跟进</el-button>
        </div>
      </form>
    </el-dialog>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Refresh, Search } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { isAxiosError } from 'axios'
import { visitMessageService, type FollowUpStatus, type VisitMessage } from '@/services/visitMessages'

const labels: Record<FollowUpStatus, string> = {
  pending: '待联系', contacted: '已联系', scheduled: '已约看', closed: '已关闭',
}
const messages = ref<VisitMessage[]>([])
const loading = ref(true)
const loadError = ref('')
const busyId = ref<number | null>(null)
const readError = ref<number | null>(null)
const keyword = ref('')
const apartmentId = ref<number | null>(null)
const selectedStatus = ref<FollowUpStatus | 'all'>('all')
const readFilter = ref<'all' | 'read' | 'unread'>('all')
const editing = ref(false)
const current = ref<VisitMessage | null>(null)
const draftStatus = ref<FollowUpStatus>('pending')
const draftNote = ref('')
const saveError = ref('')
const saving = ref(false)

function apartmentName(row: VisitMessage) {
  return row.apartment_name || `公寓 #${row.apartment_id}`
}
function unitName(row: VisitMessage) {
  return row.unit_type_name || (row.unit_type_id ? `户型 #${row.unit_type_id}` : '未指定户型')
}
function requestText(row: VisitMessage) {
  const move = row.move_in_date ? `${row.move_in_date} 入住` : '入住日期待定'
  return `${move} · ${row.lease_months ? `租 ${row.lease_months} 个月` : '租期待定'}`
}
function formatTime(value: string) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '时间未知' : date.toLocaleString('zh-CN', {
    year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false,
  })
}

// 从有权限查看的咨询中构造公寓选项，避免二次拉取无关的公寓资料。
const apartments = computed(() => new Map(messages.value.map(row => [row.apartment_id, apartmentName(row)])))
const hasFilters = computed(() => Boolean(keyword.value || apartmentId.value != null ||
  readFilter.value !== 'all' || selectedStatus.value !== 'all'))
const matches = computed(() => {
  const q = keyword.value.trim().toLowerCase()
  const phone = q.replace(/[()+（）\s-]/g, '')
  return messages.value.filter(row => {
    if (apartmentId.value !== null && row.apartment_id !== apartmentId.value) return false
    if (readFilter.value !== 'all' && row.is_read !== (readFilter.value === 'read')) return false
    if (!q || q === `#${row.id}` || q === String(row.id) || (phone && row.guest_phone.includes(phone))) return true
    return [apartmentName(row), unitName(row), row.guest_message, row.follow_up_note, row.move_in_date]
      .some(text => text?.toLowerCase().includes(q))
  })
})
const counts = computed(() => [
  { key: 'all' as const, label: '全部', count: matches.value.length },
  ...(Object.keys(labels) as FollowUpStatus[]).map(key => ({
    key, label: labels[key], count: matches.value.filter(row => row.follow_up_status === key).length,
  })),
])
const visible = computed(() => matches.value.filter(row =>
  selectedStatus.value === 'all' || row.follow_up_status === selectedStatus.value))
const unread = computed(() => visible.value.filter(row => !row.is_read).length)
function resetFilters() {
  keyword.value = ''
  apartmentId.value = null
  readFilter.value = 'all'
  selectedStatus.value = 'all'
}
async function load() {
  loading.value = true
  loadError.value = ''
  readError.value = null
  try {
    messages.value = await visitMessageService.list()
    if (apartmentId.value !== null && !apartments.value.has(apartmentId.value)) apartmentId.value = null
  } catch (error) {
    messages.value = []
    loadError.value = isAxiosError(error) && error.response?.status === 403
      ? '当前账号无权查看看房咨询' : '加载咨询失败，请稍后重试'
  } finally {
    loading.value = false
  }
}
async function markRead(row: VisitMessage) {
  if (busyId.value !== null) return
  busyId.value = row.id
  readError.value = null
  try {
    await visitMessageService.markRead(row.id)
    row.is_read = true
    ElMessage.success('已标记为已读')
  } catch {
    readError.value = row.id
  } finally {
    busyId.value = null
  }
}
function edit(row: VisitMessage) {
  current.value = row
  draftStatus.value = row.follow_up_status
  draftNote.value = row.follow_up_note ?? ''
  saveError.value = ''
  editing.value = true
}
async function save() {
  if (!current.value || saving.value) return
  saving.value = true
  saveError.value = ''
  try {
    const updated = await visitMessageService.update(current.value.id, {
      follow_up_status: draftStatus.value, follow_up_note: draftNote.value.trim() || null,
    })
    Object.assign(current.value, updated)
    editing.value = false
    ElMessage.success(`跟进已保存 · ${labels[updated.follow_up_status]}`)
  } catch (error) {
    saveError.value = isAxiosError(error) && error.response?.status === 403
      ? '当前账号无权修改这条咨询。' : '保存失败，已保留输入内容，请重试。'
  } finally {
    saving.value = false
  }
}
onMounted(load)
</script>

<style scoped>
.visits {
  flex: none; width: 100%; max-width: 1140px; margin: 0 auto; padding: 10px 0 40px;
  color: var(--text-primary); font-size: 14px; container-type: inline-size;
}
.heading, .results, .hint, .editor-actions { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
h1 { font-size: 26px; line-height: 1.3; }
.intro { margin: 6px 0 22px; line-height: 1.65; font-size: 14px; color: var(--text-secondary); }
button, select, textarea { font: inherit; color: inherit; }
button, select { cursor: pointer; }
button:disabled { cursor: wait; opacity: .6; }
button:focus-visible, select:focus-visible, textarea:focus-visible { outline: 2px solid var(--primary); outline-offset: 2px; }
.counts { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px; margin-bottom: 20px; }
.counts button {
  display: flex; justify-content: space-between; align-items: center; padding: 20px;
  background: white; border-radius: 15px; color: var(--text-secondary); border: 1px solid var(--border);
}
.counts button:hover { border-color: var(--primary); }
.counts strong { color: var(--text-primary); font-size: 26px; font-variant-numeric: tabular-nums; }
.counts [aria-pressed=true] { background: #143f38; color: white; border-color: #143f38; }
.counts [aria-pressed=true] strong { color: #ffdf98; }
.filters { display: grid; grid-template-columns: minmax(0, 1fr) 24% 160px; gap: 10px; }
.filters :deep(.el-input__wrapper) { box-shadow: 0 0 0 1px var(--border) inset; min-height: 42px; }
.filters :deep(.el-input__wrapper.is-focus) { box-shadow: 0 0 0 1px var(--primary) inset; }
.filters select, textarea { border: 1px solid var(--border); border-radius: 9px; background: white; padding: 10px; min-width: 0; }
.results { margin: 10px 0; font-size: 13px; color: var(--text-secondary); min-height: 32px; flex-wrap: wrap; }
.link { background: none; border: 0; color: var(--primary); padding: 6px 0; }
.link:hover { text-decoration: underline; }
.empty {
  background: white; border: 1px dashed var(--border); display: grid; gap: 12px; text-align: center; justify-items: center;
  border-radius: 16px; padding: 42px 16px; line-height: 1.7; color: var(--text-secondary);
}
.entry {
  display: grid; grid-template-columns: 175px minmax(0, 1fr) 106px; gap: 18px;
  background: white; border: 1px solid var(--border); padding: 20px 22px; border-radius: 16px;
  line-height: 1.6; overflow-wrap: anywhere;
}
.entry + .entry { margin-top: 12px; }
.contact, .details, .actions { display: flex; flex-direction: column; align-items: flex-start; gap: 5px; min-width: 0; }
.contact a { font-size: 16px; font-weight: 700; color: inherit; text-decoration: none; }
.contact a:hover { text-decoration: underline; }
.read, time { color: var(--text-muted); font-size: 12px; }
.read { display: inline-flex; gap: 5px; align-items: center; }
.read::before { content: ''; background: #bdcdc6; width: 7px; height: 7px; border-radius: 50%; }
.unread { color: #895314; }
.unread::before { background: #e59b39; }
h2 { font-size: 16px; }
h2 span { color: var(--primary); font-size: 14px; font-weight: 500; display: inline-block; }
.request { color: var(--text-secondary); font-size: 13px; }
.message, .note { white-space: pre-wrap; }
.message b, .note b { font-size: 12px; margin-right: 10px; font-weight: 500; color: var(--text-secondary); }
.note { width: 100%; background: #f5f8f6; border-radius: 8px; padding: 8px 10px; margin-top: 4px; }
.actions { align-items: center; gap: 8px; }
.status { font-size: 13px; font-weight: 600; color: #37554f; background: #eff2f2; padding: 3px 12px; border-radius: 20px; }
.pending { color: #884d11; background: #fff3d9; }
.contacted { color: #305b86; background: #edf5fc; }
.scheduled { color: #07594f; background: #e0f4e9; }
.edit { padding: 7px 14px; border: none; border-radius: 8px; background: var(--primary); color: white; }
.edit:hover { background: var(--primary-dark); }
.error { grid-column: 1 / -1; color: #ac3428; font-size: 14px; }
.editor { color: #143f38; overflow-y: auto; max-height: 73dvh; padding: 3px; }
.context { display: grid; gap: 4px; overflow-wrap: anywhere; line-height: 1.55; background: #f6f7f3; border-radius: 10px; padding: 12px; }
.context p { white-space: pre-wrap; max-height: 120px; overflow-y: auto; }
.context span, .context p, .hint { color: var(--text-secondary); font-size: 13px; }
fieldset { border: none; min-width: 0; margin: 18px 0; }
legend, .editor > label { font-weight: 600; display: block; margin-bottom: 8px; }
.choices { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.choices label { display: flex; align-items: center; gap: 8px; padding: 10px; border: 1px solid var(--border); border-radius: 8px; cursor: pointer; }
.choices .chosen { border-color: #087768; background: #e6f4ef; }
.choices input { accent-color: #087768; }
textarea { width: 100%; display: block; resize: vertical; line-height: 1.6; }
.hint { align-items: flex-start; margin: 8px 0 12px; line-height: 1.45; }
.editor-actions { justify-content: flex-end; margin-top: 16px; }
.editor-actions :deep(.el-button) { height: 40px; margin: 0; }
@container (max-width: 820px) {
  .counts { gap: 7px; }
  .counts button { flex-direction: column; padding: 12px 4px; gap: 4px; }
  .counts strong { font-size: 22px; }
  .entry { padding: 16px; grid-template-columns: 1fr auto; gap: 12px; }
  .contact { flex-direction: row; flex-wrap: wrap; grid-column: 1 / -1; align-items: center; gap: 6px 12px; }
  .contact time { margin-left: auto; }
  .filters { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .filters .el-input { grid-column: 1 / -1; }
}
@container (max-width: 550px) {
  h1 { font-size: 21px; }
  .intro { font-size: 13px; margin-bottom: 14px; }
  .counts { margin-bottom: 14px; gap: 4px; }
  .counts button { font-size: 12px; border-radius: 10px; padding: 10px 0; }
  .counts strong { font-size: 19px; }
  .filters { gap: 8px; }
  .filters select { padding: 10px 4px; font-size: 13px; }
  .entry { display: flex; flex-direction: column; padding: 14px; gap: 10px; }
  .contact time { width: 100%; }
  .actions { flex-direction: row; flex-wrap: wrap; border-top: 1px solid var(--border-light); padding-top: 12px; }
  .mark { order: 1; font-size: 13px; }
  .edit { order: 2; margin-left: auto; padding: 9px 12px; }
  .status { margin-right: auto; padding-inline: 8px; }
  .results { margin-block: 6px; }
}
@container (max-width: 270px) {
  .counts { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .filters { grid-template-columns: minmax(0, 1fr); }
}
</style>
