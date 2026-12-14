// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import DetailSheet from './DetailSheet.vue'
import { useMenuStore } from '../stores/menu'

/*
 * 详情弹层。依赖菜单 store 与两个接口，这里都按最小心智来：
 * 接口给固定回包，store 先塞好两条商品，只断渲染结果与抛出的事件。
 */
vi.mock('../api/client', () => ({
  fetchPlan: vi.fn(),
  fetchReviews: vi.fn(),
  fetchMenu: vi.fn()
}))

const { fetchPlan, fetchReviews } = await import('../api/client')

const ITEM = {
  id: 'c01',
  cat: 'cake',
  name: '提拉米苏',
  name_en: 'Tiramisu',
  price: 32,
  unit: '份',
  desc: '马斯卡彭与咖啡酒',
  tags: ['招牌'],
  allergens: ['奶', '蛋'],
  base_kcal: 320,
  stock: { default: 6 }
}

const OTHER = {
  id: 'd01',
  cat: 'drink',
  name: '美式',
  price: 22,
  unit: '杯',
  desc: '双份浓缩',
  tags: [],
  allergens: [],
  stock: { default: 5 }
}

function mountSheet(patch = {}) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const menu = useMenuStore()
  menu.items = [ITEM, OTHER]

  return mount(DetailSheet, {
    props: { item: { ...ITEM, ...patch } },
    global: { plugins: [pinia] }
  })
}

beforeEach(() => {
  fetchPlan.mockResolvedValue({ lines: [], reason: '' })
  fetchReviews.mockResolvedValue({ rows: [], count: 0, avg: 0 })
})

describe('DetailSheet', () => {
  it('渲染名称、英文名、价格、热量与过敏原', async () => {
    const wrapper = mountSheet()
    await flushPromises()
    expect(wrapper.find('h2').text()).toBe('提拉米苏')
    expect(wrapper.find('.name-en').text()).toBe('Tiramisu')
    expect(wrapper.find('.price').text()).toContain('¥32')
    expect(wrapper.text()).toContain('约 320 kcal / 份')
    expect(wrapper.text()).toContain('奶、蛋')
  })

  it('没标过敏原时给出提醒而不是空白', async () => {
    const wrapper = mountSheet({ allergens: [] })
    await flushPromises()
    expect(wrapper.text()).toContain('未标注，到店请再确认一次')
  })

  it('选规格加购抛出 pick，带的是商品本身', async () => {
    const wrapper = mountSheet()
    await flushPromises()
    const button = wrapper.find('.add-main')
    expect(button.text()).toBe('选规格加购')
    await button.trigger('click')
    expect(wrapper.emitted('pick')[0][0].id).toBe('c01')
  })

  it('默认规格没库存时按钮禁用并写已售罄', async () => {
    const wrapper = mountSheet({ stock: { default: 0 } })
    await flushPromises()
    const button = wrapper.find('.add-main')
    expect(button.attributes('disabled')).toBeDefined()
    expect(button.text()).toBe('已售罄')
  })

  it('没有评价时提示还没人评过', async () => {
    const wrapper = mountSheet()
    await flushPromises()
    expect(wrapper.find('.review-empty').text()).toBe('还没有人评过，买过的顾客可以说两句')
  })

  it('有评价时渲染平均分、条数、正文与店家回复', async () => {
    fetchReviews.mockResolvedValue({
      rows: [
        {
          id: 1,
          rating: 5,
          content: '奶油很轻',
          reply: '谢谢喜欢',
          created_at: '2026-12-01T10:00:00',
          images: []
        }
      ],
      count: 1,
      avg: 5
    })
    const wrapper = mountSheet()
    await flushPromises()
    expect(wrapper.find('.review-score').text()).toBe('5.0/5 · 1 条')
    expect(wrapper.find('.r-text').text()).toBe('奶油很轻')
    expect(wrapper.find('.r-reply').text()).toBe('店家回复：谢谢喜欢')
    expect(wrapper.find('.review-empty').exists()).toBe(false)
  })

  it('推荐搭配点加号抛出 add，规格用默认那套', async () => {
    fetchPlan.mockResolvedValue({
      lines: [
        { item_id: 'd01', name: '美式', qty: 1, line_total: 22 },
        { item_id: 'c01', name: '提拉米苏', qty: 1, line_total: 32 }
      ],
      reason: '一甜一苦刚好'
    })
    const wrapper = mountSheet()
    await flushPromises()

    // 推荐里要去掉当前这道，只留另一道
    const picks = wrapper.findAll('.pick')
    expect(picks).toHaveLength(1)
    expect(wrapper.find('.pick-name').text()).toBe('美式')
    expect(wrapper.find('.reason').text()).toBe('一甜一苦刚好')

    await wrapper.find('.pick button').trigger('click')
    expect(wrapper.emitted('add')[0][0].item.id).toBe('d01')
  })

  it('推荐接口失败时给一句人话，不抛异常', async () => {
    fetchPlan.mockRejectedValue(new Error('推荐没能取回来'))
    const wrapper = mountSheet()
    await flushPromises()
    expect(wrapper.find('.hint.err').text()).toBe('推荐没能取回来')
  })

  it('关闭按钮与遮罩空白处都抛 close', async () => {
    const wrapper = mountSheet()
    await flushPromises()
    await wrapper.find('.close').trigger('click')
    await wrapper.find('.mask').trigger('click')
    expect(wrapper.emitted('close')).toHaveLength(2)
  })
})
