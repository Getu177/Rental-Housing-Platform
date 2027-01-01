// 看房咨询工作台回归测试，使用模拟接口覆盖跟进、阅读和异常重试。
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ElementPlus from 'element-plus'
import VisitMessages from '@/views/landlord/VisitMessages.vue'
import type { VisitMessage } from '@/services/visitMessages'

const api = vi.hoisted(() => ({ get: vi.fn(), put: vi.fn(), patch: vi.fn() }))
vi.mock('@/services/api', () => ({ default: api }))

const sample: VisitMessage = {
  id: 12, apartment_id: 31, apartment_name: '学府公寓',
  unit_type_id: 84, unit_type_name: 'Studio A', move_in_date: '2027-09-01', lease_months: 9,
  guest_phone: '+440000000012', guest_message: '可以视频看房吗？',
  is_read: false, created_at: '2026-12-13T03:05:00Z', updated_at: null,
  follow_up_status: 'pending', follow_up_note: null,
}
const other: VisitMessage = {
  ...sample, id: 13, apartment_id: 42, apartment_name: '河滨公寓', guest_phone: '+440000000013',
  unit_type_id: null, unit_type_name: null, move_in_date: null, lease_months: null,
  guest_message: null, is_read: true, follow_up_status: 'scheduled', follow_up_note: '周一线下看房',
}
async function render() {
  const wrapper = mount(VisitMessages, {
    global: {
      plugins: [ElementPlus],
      stubs: { ElDialog: { props: ['modelValue'], template: '<div v-if="modelValue"><slot /></div>' } },
    },
  })
  await flushPromises()
  return wrapper
}

describe('看房咨询工作台', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    api.get.mockResolvedValue({ data: [sample, other] })
  })

  it('展示公寓、户型、入住需求，标记已读不会改变待联系状态', async () => {
    const page = await render()
    expect(api.get).toHaveBeenCalledWith('/apartment/admin/getVisitMessageList', expect.anything())
    const row = page.get('[data-visit="12"]')
    expect(row.text()).toContain('学府公寓')
    expect(row.text()).toContain('Studio A')
    expect(row.text()).toContain('2027-09-01 入住 · 租 9 个月')
    expect(page.get('[data-visit="13"]').text()).toContain('未指定户型')
    await row.get('.mark').trigger('click')
    await flushPromises()
    expect(api.put).toHaveBeenCalledWith('/apartment/admin/markVisitMsgRead', null,
      expect.objectContaining({ params: { messageId: 12 } }))
    expect(row.get('.read').text()).toContain('已读')
    expect(row.get('.status').text()).toBe('待联系')
    expect(api.patch).not.toHaveBeenCalled()
    page.unmount()
  })

  it('跟进成功后按接口回执同步统计和备注，不暗中标为已读', async () => {
    const page = await render()
    api.patch.mockResolvedValue({ data: { ...sample, follow_up_status: 'contacted', follow_up_note: '微信已联系' } })
    await page.get('[data-visit="12"] .edit').trigger('click')
    await page.get('input[value="contacted"]').setValue()
    await page.get('textarea').setValue(' 微信已联系 ')
    await page.get('form').trigger('submit')
    await flushPromises()
    expect(api.patch).toHaveBeenCalledWith('/apartment/admin/visit-messages/12',
      { follow_up_status: 'contacted', follow_up_note: '微信已联系' }, expect.anything())
    expect(page.get('[data-status="pending"] strong').text()).toBe('0')
    expect(page.get('[data-status="contacted"] strong').text()).toBe('1')
    expect(page.get('[data-visit="12"] .note').text()).toContain('微信已联系')
    expect(page.get('[data-visit="12"] .read').text()).toContain('未读')
    expect(api.put).not.toHaveBeenCalled()
    page.unmount()
  })

  it('支持已读、公寓、关键词、进度的组合筛选及重置', async () => {
    const page = await render()
    const input = page.get('.filters input')
    await input.setValue('#12')
    expect(page.findAll('.entry')).toHaveLength(1)
    await input.setValue('+44 0000-0000-12')
    expect(page.find('[data-visit="12"]').exists()).toBe(true)
    await input.setValue('周一')
    expect(page.get('[data-status="scheduled"] strong').text()).toBe('1')
    await page.get('[data-status="pending"]').trigger('click')
    expect(page.text()).toContain('没有符合筛选条件')
    await page.get('.results .link').trigger('click')
    expect(page.findAll('.entry')).toHaveLength(2)
    await page.get('select[aria-label="阅读状态"]').setValue('read')
    expect(page.findAll('.entry')).toHaveLength(1)
    await page.get('select[aria-label="意向公寓"]').setValue('31')
    expect(page.findAll('.entry')).toHaveLength(0)
    page.unmount()
  })

  it('跟进失败保留草稿，重试允许关闭并清空内部备注', async () => {
    api.patch.mockRejectedValueOnce(new Error('超时')).mockResolvedValueOnce({
      data: { ...other, follow_up_status: 'closed', follow_up_note: null },
    })
    const page = await render()
    await page.get('[data-visit="13"] .edit').trigger('click')
    await page.get('input[value="closed"]').setValue()
    await page.get('textarea').setValue('暂存的草稿')
    await page.get('form').trigger('submit')
    await flushPromises()
    expect(page.get('[role="alert"]').text()).toContain('保存失败')
    expect((page.get('textarea').element as HTMLTextAreaElement).value).toBe('暂存的草稿')
    expect(page.get('[data-visit="13"] .status').text()).toBe('已约看')
    await page.get('textarea').setValue('')
    await page.get('form').trigger('submit')
    await flushPromises()
    expect(api.patch).toHaveBeenLastCalledWith('/apartment/admin/visit-messages/13',
      { follow_up_status: 'closed', follow_up_note: null }, expect.anything())
    expect(page.get('[data-visit="13"] .status').text()).toBe('已关闭')
    expect(page.find('[data-visit="13"] .note').exists()).toBe(false)
    page.unmount()
  })

  it('区分没有权限和没有咨询，允许重试', async () => {
    api.get.mockRejectedValueOnce({ isAxiosError: true, response: { status: 403 } })
      .mockResolvedValueOnce({ data: [] })
    const page = await render()
    expect(page.get('[role="alert"]').text()).toContain('无权查看')
    await page.get('.empty button').trigger('click')
    await flushPromises()
    expect(page.text()).toContain('暂无看房咨询')
    page.unmount()
  })
})
