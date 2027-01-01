import { mount, flushPromises } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import StudentVisitDialog from '@/components/StudentVisitDialog.vue'
import { requestVisit } from '@/services/studentVisit'
import { agentStayQuery, stayQuery } from '@/utils/stayQuery'

vi.mock('@/services/studentVisit', () => ({ requestVisit: vi.fn() }))
vi.mock('@/services/api', () => ({ toUserFriendly: () => '网络异常' }))

describe('咨询意向', () => {
  it('只填入准确日期和明确的租期', () => {
    expect(agentStayQuery({ available_from: '20280901', min_lease_months: 6, max_lease_months: 6 }))
      .toEqual({ move_in_date: '2028-09-01', lease_months: '6' })
    expect(agentStayQuery({ available_from: '2028-09', min_lease_months: 3, max_lease_months: 6 })).toEqual({})
    expect(stayQuery('2027-02-29', 121)).toEqual({})
    expect(stayQuery('2028-02-29', '0')).toEqual({ move_in_date: '2028-02-29' })
  })

  beforeEach(() => vi.mocked(requestVisit).mockReset())
  async function render() {
    const wrapper = mount(StudentVisitDialog, {
      props: { modelValue: false, apartmentId: 11, buildingName: '学府公寓', unit: { id: 12, name: 'Studio' },
        moveInDate: '2099-09-01', leaseMonths: '6' },
      global: { stubs: { ElDialog: { props: ['modelValue'], template: '<div v-if="modelValue"><slot/><slot name="footer"/></div>' }, ElButton: true, ElIcon: true } },
    })
    await wrapper.setProps({ modelValue: true })
    return wrapper
  }
  it('校验国际电话，连点只提交一次并显示回执', async () => {
    const wrapper = await render()
    const form = wrapper.get('form')
    const phone = form.get('input[type=tel]')
    await phone.setValue('12345')
    await form.trigger('submit')
    expect(wrapper.get('[role=alert]').text()).toContain('国际区号')
    expect(requestVisit).not.toHaveBeenCalled()
    await phone.setValue('+44 (7700) 900-123')
    let complete!: () => void
    vi.mocked(requestVisit).mockReturnValueOnce(new Promise(resolve => {
      complete = () => resolve({ ok: true, id: 4, message: '提交成功' })
    }))
    await form.trigger('submit')
    await form.trigger('submit')
    expect(requestVisit).toHaveBeenCalledTimes(1)
    expect(requestVisit).toHaveBeenCalledWith({ apartmentId: 11, unitTypeId: 12, guestPhone: '+447700900123',
      guestMessage: '', moveInDate: '2099-09-01', leaseMonths: 6 })
    complete()
    await flushPromises()
    expect(wrapper.get('.visit-receipt').text()).toContain('#4')
    expect(wrapper.text()).not.toContain('7700')
    wrapper.unmount()
  })

  it('发送失败保留留言，关闭重开清除联系方式和留言', async () => {
    const wrapper = await render()
    vi.mocked(requestVisit).mockRejectedValueOnce(new Error())
    await wrapper.get('input[type=tel]').setValue('13800000000')
    await wrapper.get('textarea').setValue('想看房')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[role=alert]').text()).toBe('网络异常')
    expect(wrapper.get('textarea').element.value).toBe('想看房')
    await wrapper.setProps({ modelValue: false })
    await wrapper.setProps({ modelValue: true })
    expect(wrapper.get('textarea').element.value).toBe('')
    expect((wrapper.get('input[type=tel]').element as HTMLInputElement).value).toBe('')
    wrapper.unmount()
  })
})
