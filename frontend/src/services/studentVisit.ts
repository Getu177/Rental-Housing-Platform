// 学生端看房咨询入口，只有实际填写的意向条件才发往后端。
import api from './api'

export interface VisitApplication {
  apartmentId: number
  unitTypeId?: number
  moveInDate?: string
  leaseMonths?: number
  guestPhone: string
  guestMessage: string
}

export interface VisitReceipt {
  ok: boolean
  id?: number
  message: string
}

export async function requestVisit(payload: VisitApplication): Promise<VisitReceipt> {
  const { data } = await api.post<VisitReceipt>('/apartment/submitVisitApply', payload)
  if (!data.ok) throw new Error('咨询提交失败，请稍后重试')
  return data
}
