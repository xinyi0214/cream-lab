// @vitest-environment jsdom
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ProductCard from './ProductCard.vue'

/*
 * 菜单卡。这层只断两件事：该显示的字有没有出来，点了按钮抛的是什么。
 * 样式、间距、颜色一律不管，那些改一版截图更快。
 */
const ITEM = {
  id: 'c01',
  cat: 'cake',
  name: '提拉米苏',
  name_en: 'Tiramisu',
  price: 32,
  unit: '份',
  desc: '马斯卡彭与咖啡酒，撒可可粉',
  tags: ['招牌', '含酒'],
  allergens: ['奶', '蛋'],
  base_kcal: 320,
  stock: { default: 8 }
}

function mountCard(patch = {}) {
  return mount(ProductCard, { props: { item: { ...ITEM, ...patch } } })
}

describe('ProductCard', () => {
  it('渲染名称、英文名、描述与价格', () => {
    const wrapper = mountCard()
    expect(wrapper.find('.name').text()).toBe('提拉米苏')
    expect(wrapper.find('.name-en').text()).toBe('Tiramisu')
    expect(wrapper.find('.desc').text()).toContain('马斯卡彭')
    expect(wrapper.find('.price').text()).toContain('¥32')
    expect(wrapper.find('.price').text()).toContain('/份')
    expect(wrapper.find('.price').text()).toContain('320 kcal')
  })

  it('有过敏原就列出来，没有就写未标注', () => {
    expect(mountCard().find('.allergens').text()).toBe('含 奶、蛋')
    expect(mountCard({ allergens: [] }).find('.allergens').text()).toBe('未标注过敏原')
  })

  it('名字是按钮，点了抛出 detail 和这一条商品', async () => {
    const wrapper = mountCard()
    await wrapper.find('.name-link').trigger('click')
    expect(wrapper.emitted('detail')).toHaveLength(1)
    expect(wrapper.emitted('detail')[0][0].id).toBe('c01')
  })

  it('加号抛出 add，带整条商品而不是 id', async () => {
    const wrapper = mountCard()
    await wrapper.find('.add').trigger('click')
    expect(wrapper.emitted('add')).toHaveLength(1)
    expect(wrapper.emitted('add')[0][0].name).toBe('提拉米苏')
  })

  it('库存为 0 时按钮禁用，文案换成售罄，点了也不抛事件', async () => {
    const wrapper = mountCard({ stock: { default: 0 } })
    const button = wrapper.find('.add')
    expect(button.attributes('disabled')).toBeDefined()
    expect(button.text()).toBe('售罄')
    expect(button.attributes('aria-label')).toBe('提拉米苏 已售罄')
    await button.trigger('click')
    expect(wrapper.emitted('add')).toBeUndefined()
  })

  it('售罄标记同时挂在卡片上，样式靠它做灰度', () => {
    expect(mountCard().classes()).not.toContain('sold')
    expect(mountCard({ stock: { default: 0 } }).classes()).toContain('sold')
  })
})
