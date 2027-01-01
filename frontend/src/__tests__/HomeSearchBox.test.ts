// 首页快捷选校、切换关键词和 AI 入口的路由回归测试
import { afterEach, beforeEach, describe, it, expect, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ElementPlus from 'element-plus'
import HomeSearchBox from '@/components/HomeSearchBox.vue'

const { get, push, geocodeAddress } = vi.hoisted(() => ({
  get: vi.fn(), push: vi.fn(), geocodeAddress: vi.fn(),
}))
vi.mock('vue-router', () => ({ useRouter: () => ({ push }) }))
vi.mock('@/services/api', () => ({ default: { get } }))
vi.mock('@/services/property', () => ({ propertyService: { geocodeAddress } }))

const first = { id: 21, name: 'West Campus', name_cn: '西校区' }
const second = { id: 91, name: 'East Campus', name_cn: '东校区' }

function render() {
  return mount(HomeSearchBox, { global: { plugins: [ElementPlus] } })
}

describe('首页选校', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    get.mockImplementation((_path, { params }) => Promise.resolve({
      data: params.q
        ? { matching_universities: [params.q === '西' ? first : second] }
        : { popular_universities: [first, second] },
    }))
  })
  afterEach(() => { vi.useRealTimers() })

  it('快捷选择按学校 ID 搜索，不重新猜测同名校区', async () => {
    const wrapper = render()
    await flushPromises()
    await wrapper.findAll('.quick-tag')[1].trigger('click')
    expect(push).toHaveBeenCalledWith({
      name: 'search', query: expect.objectContaining({ uni_id: '91', uni_name: '东校区', radius: '5' }),
    })
    expect(geocodeAddress).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('快速换词并回车时不会提交旧建议', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    const wrapper = render()
    await flushPromises()
    const input = wrapper.find('input')
    await input.setValue('西')
    await vi.advanceTimersByTimeAsync(310)
    expect(wrapper.find('.suggestions-panel').text()).toContain('西校区')
    await input.setValue('东')
    await input.trigger('keyup', { key: 'Enter' })
    await flushPromises()
    expect(push).toHaveBeenCalledWith({
      name: 'search', query: expect.objectContaining({ uni_id: '91', q: '东' }),
    })
    wrapper.unmount()
  })

  it('切换到 AI 后保留已输入的找房需求', async () => {
    const wrapper = render()
    await wrapper.find('input').setValue('学校附近，步行十五分钟')
    await wrapper.findAll('.tab-btn')[1].trigger('click')
    await wrapper.find('.send-btn').trigger('click')
    expect(push).toHaveBeenCalledWith({ path: '/ai-search', query: { q: '学校附近，步行十五分钟' } })
    wrapper.unmount()
  })
})
