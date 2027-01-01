// 机构工作台只请求当前账号可见的看房咨询，阅读与跟进使用独立接口。
import type { AxiosRequestConfig } from 'axios'
import api from './api'

export type FollowUpStatus = 'pending' | 'contacted' | 'scheduled' | 'closed'

export interface FollowUp {
  follow_up_status: FollowUpStatus
  follow_up_note: string | null
}

export interface VisitMessage extends FollowUp {
  id: number
  apartment_id: number
  apartment_name: string | null
  guest_phone: string
  guest_message: string | null
  is_read: boolean
  created_at: string
  updated_at: string | null
  unit_type_id: number | null
  unit_type_name: string | null
  move_in_date: string | null
  lease_months: number | null
}

// 页面在对应的列表或编辑框内显示错误，避免全局再次弹出提示。
const options: AxiosRequestConfig & { _handled: boolean } = { _handled: true }
const base = '/apartment/admin'

export const visitMessageService = {
  async list(): Promise<VisitMessage[]> {
    const { data } = await api.get<VisitMessage[]>(`${base}/getVisitMessageList`, options)
    if (!Array.isArray(data)) throw new Error('咨询列表格式有误')
    // 旧记录未写入跟进状态时，也不能把已读视为已联系。
    return data.map(row => ({ ...row, follow_up_status: row.follow_up_status ?? 'pending' }))
  },

  async markRead(id: number): Promise<void> {
    await api.put(`${base}/markVisitMsgRead`, null, { ...options, params: { messageId: id } })
  },

  async update(id: number, patch: FollowUp): Promise<VisitMessage> {
    const { data } = await api.patch<VisitMessage>(`${base}/visit-messages/${id}`, patch, options)
    if (data?.id !== id || !data.follow_up_status) throw new Error('未收到跟进结果')
    return data
  },
}
