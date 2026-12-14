// @vitest-environment jsdom
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ComboCard from './ComboCard.vue'

const COMBO = {
  id: 'k01',
  name: '两人下午茶',
  name_en: 'Tea for Two',
  desc: '两块蛋糕配两杯饮品',
  final_price: 58,
  list_price: 68,
  saving: 10
}

const LINES = [
  { id: 'c01', name: '提拉米苏', qty: 1, allergens: ['奶', '蛋'] },
  { id: 'd01', name: '燕麦拿铁', qty: 2, allergens: ['奶'] }
]

function mountCombo(patch = {}) {
  return mount(ComboCard, { props: { combo: { ...COMBO, ...patch }, lines: LINES } })
}

describe('ComboCard', () => {
  it('渲染套餐名、套餐价、原价与省多少', () => {
    const wrapper = mountCombo()
    expect(wrapper.find('h3').text()).toBe('两人下午茶')
    expect(wrapper.find('.price').text()).toContain('¥58')
    expect(wrapper.find('.price').text()).toContain('原价 ¥68')
    expect(wrapper.find('.save').text()).toBe('省 ¥10')
  })

  it('成员按份数拼成一行', () => {
    expect(mountCombo().find('.contents').text()).toBe('提拉米苏×1、燕麦拿铁×2')
  })

  it('过敏原取成员的并集，去重后展示', () => {
    expect(mountCombo().find('.allergens').text()).toBe('含 奶、蛋')
    expect(mountCombo().find('.allergens').classes()).not.toContain('none')
  })

  it('默认收起，点开才出现成员图与收起字样', async () => {
    const wrapper = mountCombo()
    const art = wrapper.find('.art')
    expect(art.attributes('aria-expanded')).toBe('false')
    expect(wrapper.find('.members').exists()).toBe(false)

    await art.trigger('click')
    expect(wrapper.find('.members').exists()).toBe(true)
    expect(wrapper.findAll('.member')).toHaveLength(2)
    expect(wrapper.find('.more').text()).toBe('收起')
    expect(wrapper.find('.art').attributes('aria-expanded')).toBe('true')
  })

  it('点加入抛出整个套餐对象', async () => {
    const wrapper = mountCombo()
    await wrapper.find('.add').trigger('click')
    expect(wrapper.emitted('add')).toHaveLength(1)
    expect(wrapper.emitted('add')[0][0]).toMatchObject({ id: 'k01', final_price: 58 })
  })
})
