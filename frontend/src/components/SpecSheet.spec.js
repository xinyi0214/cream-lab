// @vitest-environment jsdom
import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'

import SpecSheet from './SpecSheet.vue'

/*
 * 规格弹层。这里要断的是选择逻辑本身：
 * 单选换选项、多选上限、数量加减、售罄不许提交、确认时抛的是哪份规格。
 * 价格不在这里断，前端不算钱，价格由后端返回，断它等于把接口实现抄一遍。
 */
vi.mock('../api/client', () => ({
  executeCart: vi.fn(() => Promise.resolve({ cart: [{ unit_price: 32, line_total: 32 }], totals: {} }))
}))

const ITEM = {
  id: 'd02',
  name: '燕麦拿铁',
  desc: '双份浓缩加燕麦奶',
  price: 32,
  unit: '杯',
  allergens: ['奶'],
  base_kcal: 150,
  stock: { default: 9 },
  specs: [
    {
      key: 'size',
      label: '杯型',
      type: 'single',
      default: '中杯',
      options: [
        { label: '中杯', delta: 0 },
        { label: '大杯', delta: 6, kcal_delta: 80 }
      ]
    },
    {
      key: 'sweet',
      label: '甜度',
      type: 'single',
      default: '标准',
      options: [{ label: '标准' }, { label: '少糖', kcal_delta: -35 }]
    },
    {
      key: 'addon',
      label: '加料',
      type: 'multi',
      max: 2,
      options: [
        { label: '可可粉' },
        { label: '燕麦奶', delta: 3 },
        { label: '双份浓缩', delta: 5 }
      ]
    }
  ]
}

function mountSheet(patch = {}) {
  return mount(SpecSheet, { props: { item: { ...ITEM, ...patch } } })
}

function chip(wrapper, label) {
  return wrapper.findAll('.chip').find((node) => node.text().startsWith(label))
}

describe('SpecSheet', () => {
  it('打开就按默认规格选中单选组，多选组为空', () => {
    const wrapper = mountSheet()
    expect(chip(wrapper, '中杯').classes()).toContain('on')
    expect(chip(wrapper, '标准').classes()).toContain('on')
    expect(chip(wrapper, '可可粉').classes()).not.toContain('on')
  })

  it('单选组换一项，选中状态跟着走', async () => {
    const wrapper = mountSheet()
    await chip(wrapper, '大杯').trigger('click')
    expect(chip(wrapper, '大杯').classes()).toContain('on')
    expect(chip(wrapper, '中杯').classes()).not.toContain('on')
  })

  it('多选组最多选到上限，再点第三个不再加', async () => {
    const wrapper = mountSheet()
    await chip(wrapper, '可可粉').trigger('click')
    await chip(wrapper, '燕麦奶').trigger('click')
    await chip(wrapper, '双份浓缩').trigger('click')
    expect(chip(wrapper, '可可粉').classes()).toContain('on')
    expect(chip(wrapper, '燕麦奶').classes()).toContain('on')
    expect(chip(wrapper, '双份浓缩').classes()).not.toContain('on')
  })

  it('再点一次已选中的多选项就取消', async () => {
    const wrapper = mountSheet()
    await chip(wrapper, '可可粉').trigger('click')
    await chip(wrapper, '可可粉').trigger('click')
    expect(chip(wrapper, '可可粉').classes()).not.toContain('on')
  })

  it('数量最少 1，减号在 1 时禁用，加号能到 2', async () => {
    const wrapper = mountSheet()
    const minus = wrapper.find('.qty button[aria-label="减少"]')
    const plus = wrapper.find('.qty button[aria-label="增加"]')
    expect(minus.attributes('disabled')).toBeDefined()
    await plus.trigger('click')
    expect(wrapper.find('.qty span').text()).toBe('2')
    expect(minus.attributes('disabled')).toBeUndefined()
  })

  it('确认时抛的是当前规格与份数，不是默认规格', async () => {
    const wrapper = mountSheet()
    await chip(wrapper, '大杯').trigger('click')
    await chip(wrapper, '可可粉').trigger('click')
    await wrapper.find('.qty button[aria-label="增加"]').trigger('click')
    await wrapper.find('.submit').trigger('click')

    const [payload] = wrapper.emitted('confirm')[0]
    expect(payload.item.id).toBe('d02')
    expect(payload.spec.size).toEqual(['大杯'])
    expect(payload.spec.addon).toEqual(['可可粉'])
    expect(payload.qty).toBe(2)
  })

  it('售罄时提交按钮禁用，文案换成已售罄，点了不抛事件', async () => {
    const wrapper = mountSheet({ stock: { default: 0 } })
    const submit = wrapper.find('.submit')
    expect(submit.attributes('disabled')).toBeDefined()
    expect(submit.text()).toContain('已售罄')
    await submit.trigger('click')
    expect(wrapper.emitted('confirm')).toBeUndefined()
  })

  it('关闭按钮与遮罩空白处都抛 close', async () => {
    const wrapper = mountSheet()
    await wrapper.find('.close').trigger('click')
    await wrapper.find('.mask').trigger('click')
    expect(wrapper.emitted('close')).toHaveLength(2)
  })
})
