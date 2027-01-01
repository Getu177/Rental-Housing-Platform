<!-- 学生咨询表单。展示接收人、户型及入住计划，保留提交回执。 -->
<template>
  <el-dialog v-model="open" :title="receipt ? '咨询已提交' : '联系公寓管理员'" class="student-visit"
    width="min(480px, 94vw)" align-center :close-on-click-modal="false" :show-close="!sending"
    :close-on-press-escape="!sending" destroy-on-close>
    <section v-if="receipt" role="status" class="visit-receipt">
      <el-icon size="34"><CircleCheckFilled /></el-icon>
      <h3>{{ buildingName }}<template v-if="unit"> · {{ unit.name }}</template></h3>
      <p v-if="receipt.id">咨询编号 <b>#{{ receipt.id }}</b></p>
      <p>{{ receipt.message || '公寓管理员将根据你的联系方式回复。' }}</p>
      <p>本次咨询不锁定房间，也不会产生费用。</p>
    </section>
    <template v-else>
      <div class="visit-summary">
        <strong>{{ buildingName }}</strong>
        <span v-if="unit">{{ unit.name }}<template v-if="listedPrice"> · {{ listedPrice }}</template></span>
        <span v-else>咨询整栋公寓，暂未指定户型</span>
      </div>
      <form id="student-visit-form" @submit.prevent="submit" class="visit-fields">
        <label class="full">联系电话
          <input type="tel" required v-model.trim="form.phone" maxlength="32" autocomplete="tel"
            placeholder="大陆手机号或 + 国际区号及号码" :disabled="sending" />
        </label>
        <label>入住日期（选填）
          <input type="date" v-model="form.move" :min="today" :disabled="sending" />
        </label>
        <label>租期（月，选填）
          <input type="number" v-model="form.months" min="1" max="120" step="1" inputmode="numeric" placeholder="例如 6" :disabled="sending" />
        </label>
        <p class="full caution" v-if="warning">{{ warning }}，可以留言询问其他安排。</p>
        <label class="full">留言（选填）
          <textarea v-model="form.note" rows="3" maxlength="500" :disabled="sending"
            placeholder="例如，想了解账单包含哪些费用，是否可以线上看房。"></textarea>
        </label>
        <small class="full">公寓管理员会收到你的联系方式和咨询内容，用于回复本次需求。请勿填写证件号或付款信息。</small>
        <p role="alert" v-if="failure" class="full error">{{ failure }}</p>
      </form>
      <slot />
    </template>
    <template #footer>
      <el-button v-if="receipt" type="primary" @click="open = false">完成</el-button>
      <template v-else>
        <el-button :disabled="sending" @click="open = false">取消</el-button>
        <el-button type="primary" native-type="submit" form="student-visit-form" :loading="sending">发送咨询</el-button>
      </template>
    </template>
  </el-dialog>
</template>
<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { CircleCheckFilled } from '@element-plus/icons-vue'
import { formatPrice } from '@/data/currency'
import { requestVisit, type VisitReceipt } from '@/services/studentVisit'
import { stayQuery } from '@/utils/stayQuery'
import { toUserFriendly } from '@/services/api'

type VisitUnit = {
  id: number
  name: string
  base_rent?: number
  currency?: string
  rent_period?: string
  available_from?: string
  min_stay_months?: number
}
const open = defineModel<boolean>({ required: true })
const props = defineProps<{
  apartmentId: number
  buildingName: string
  unit?: VisitUnit
  moveInDate?: string
  leaseMonths?: string
}>()
const form = reactive({ phone: '', move: '', months: '' as number | string, note: '' })
const today = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10)
const receipt = ref<VisitReceipt>()
const failure = ref('')
const sending = ref(false)
const listedPrice = computed(() => {
  const u = props.unit
  if (!u?.currency || !u.base_rent || u.base_rent <= 0) return ''
  const period = u.rent_period === 'weekly' ? '/周' : u.rent_period === 'monthly' ? '/月' : ' · 周期待确认'
  return formatPrice(u.base_rent, u.currency) + period
})
const warning = computed(() => {
  const u = props.unit
  if (form.move && u?.available_from && form.move < u.available_from) return '早于该户型最早入住日'
  if (form.months && u?.min_stay_months && Number(form.months) < u.min_stay_months) return '短于该户型最短租期'
  return ''
})
watch(open, (visible) => {
  if (!visible) return
  const query = stayQuery(props.moveInDate, props.leaseMonths)
  failure.value = ''
  receipt.value = undefined
  form.phone = ''
  form.note = ''
  form.move = query.move_in_date >= today ? query.move_in_date : ''
  form.months = query.lease_months || ''
})
async function submit() {
  if (sending.value || receipt.value) return
  failure.value = ''
  const phone = form.phone.replace(/[ ()（）-]/g, '')
  if (!/^(?:1[3-9][0-9]{9}|[+][1-9][0-9]{6,14})$/.test(phone)) {
    failure.value = '请填写大陆手机号或带 + 国际区号的电话号码'
    return
  }
  const dates = stayQuery(form.move, form.months)
  if ((form.move && (!dates.move_in_date || form.move < today)) || (form.months !== '' && !dates.lease_months)) {
    failure.value = '请检查入住日期，租期应为 1 到 120 之间的整月数'
    return
  }
  sending.value = true
  try {
    receipt.value = await requestVisit({
      apartmentId: props.apartmentId, unitTypeId: props.unit?.id,
      guestPhone: phone, guestMessage: form.note.trim(),
      moveInDate: dates.move_in_date, leaseMonths: dates.lease_months ? Number(dates.lease_months) : undefined,
    })
    form.phone = ''
    form.note = ''
  } catch (error) {
    failure.value = toUserFriendly(error) || '发送失败，请稍后重试'
  } finally {
    sending.value = false
  }
}
</script>
<style scoped>
.visit-summary,.visit-receipt { padding:16px; display:grid; gap:6px; border-radius:14px; background:#edf6f0; color:#17473e; line-height:1.6; overflow-wrap:anywhere }
.visit-summary strong { font-size:17px }
.visit-receipt { justify-items:center; text-align:center; padding:24px 16px }
.visit-receipt h3,.visit-receipt p,.visit-fields p { margin:0 }
.visit-fields { margin-top:18px; display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:14px 10px; color:#173b33 }
.visit-fields .full { grid-column:1/-1 }
.visit-fields label { min-width:0; display:grid; gap:6px; font-size:13px; font-weight:600 }
.visit-fields input,.visit-fields textarea { padding:10px; border:1px solid #cbdad4; border-radius:9px; min-width:0; width:100%; font-family:inherit; font-size:14px; font-weight:400; line-height:1.5; color:#183e35; background:white; box-sizing:border-box }
.visit-fields textarea { resize:vertical; font-family:inherit }
.visit-fields input:focus,.visit-fields textarea:focus { outline:2px solid #078570 }
.visit-fields small,.visit-fields p { line-height:1.6; font-size:12px }
.visit-fields small { color:#59716a }
.visit-fields .caution { color:#855a1b }
.visit-fields .error { color:#b43832 }
:global(.student-visit.el-dialog) { border-radius:18px; padding:20px }
:global(.student-visit .el-dialog__body) { max-height:calc(100dvh - 174px); overflow-y:auto }
@media(max-width:480px){.visit-fields label { font-size:12px } .visit-fields input,.visit-fields textarea { padding:8px 6px; font-size:16px }}
</style>
