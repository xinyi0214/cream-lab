// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import CheckoutSheet from './CheckoutSheet.vue'
import { useCartStore } from '../stores/cart'

/*
 * 结算层。金额全部来自后端，这里只断「把服务端给的数字原样显示」和「下单时传了什么」。
 * 前端一次乘法都不做，所以测试里也不该出现计算期望值。
 */
vi.mock('../api/client', () => ({
  placeOrder: vi.fn(),
  fetchMenu: vi.fn()
}))

const { placeOrder } = await import('../api/client')

const LINE = {
  key: 'c01|-|sweet:标准',
  item_id: 'c01',
  name: '提拉米苏',
  unit: '份',
  qty: 2,
  unit_price: 32,
  line_total: 64,
  spec: { sweet: ['标准'] }
}

function mountSheet(lines = [LINE], totals = { count: 2, subtotal: 64, discount: 0, total: 64 }) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const cart = useCartStore()
  cart.lines = lines
  cart.totals = totals

  return mount(CheckoutSheet, { global: { plugins: [pinia] } })
}

beforeEach(() => {
  placeOrder.mockResolvedValue({
    order_no: 'CY202612140003',
    dining: '堂食',
    eta_minutes: 12,
    count: 2,
    total: 64,
    discount: 0
  })
})

describe('CheckoutSheet', () => {
  it('空车时确认下单禁用，合计写 0', () => {
    const wrapper = mountSheet([], { count: 0, subtotal: 0, discount: 0, total: 0 })
    expect(wrapper.find('.primary').attributes('disabled')).toBeDefined()
    expect(wrapper.find('.sum').text()).toContain('合计 0 件')
    expect(wrapper.find('.sum strong').text()).toBe('¥0')
  })

  it('有商品时逐行渲染名称、规格、份数与小计', () => {
    const wrapper = mountSheet()
    const row = wrapper.find('.lines li')
    expect(row.find('.n').text()).toBe('提拉米苏')
    expect(row.find('.sp').text()).toBe('标准')
    expect(row.find('.q').text()).toBe('×2')
    expect(row.find('.p').text()).toBe('¥64')
  })

  it('没有优惠时不显示省了多少，有优惠才显示原价与省额', () => {
    expect(mountSheet().find('.save').exists()).toBe(false)

    const wrapper = mountSheet([LINE], { count: 2, subtotal: 72, discount: 8, total: 64 })
    expect(wrapper.find('.save').text()).toBe('原价 ¥72，套餐省 ¥8')
  })

  it('默认自取，点堂食后选中状态换过去', async () => {
    const wrapper = mountSheet()
    const [pickup, dineIn] = wrapper.findAll('.seg button')
    expect(pickup.classes()).toContain('on')
    await dineIn.trigger('click')
    expect(dineIn.classes()).toContain('on')
    expect(pickup.classes()).not.toContain('on')
  })

  it('下单只传商品、份数与规格，备注去掉首尾空格', async () => {
    const wrapper = mountSheet()
    await wrapper.findAll('.seg button')[1].trigger('click')
    await wrapper.find('.remark').setValue('  不要餐具  ')
    await wrapper.find('.primary').trigger('click')
    await flushPromises()

    expect(placeOrder).toHaveBeenCalledWith(
      [{ item_id: 'c01', qty: 2, spec: { sweet: ['标准'] } }],
      '堂食',
      '不要餐具'
    )
  })

  it('下单成功后换成取餐单，显示单号与等待时间', async () => {
    const wrapper = mountSheet()
    await wrapper.find('.primary').trigger('click')
    await flushPromises()

    expect(wrapper.find('.stamp').text()).toBe('已下单')
    expect(wrapper.find('.no').text()).toBe('CY202612140003')
    expect(wrapper.find('.eta').text()).toContain('堂食')
    expect(wrapper.find('.eta').text()).toContain('12 分钟')
  })

  it('成功态点好关闭，并把订单清掉', async () => {
    const wrapper = mountSheet()
    await wrapper.find('.primary').trigger('click')
    await flushPromises()
    await wrapper.find('.wide').trigger('click')
    expect(wrapper.emitted('close')).toHaveLength(1)
    expect(wrapper.find('.stamp').exists()).toBe(false)
  })

  it('确认态关闭按钮抛 close', async () => {
    const wrapper = mountSheet()
    await wrapper.find('.x').trigger('click')
    expect(wrapper.emitted('close')).toHaveLength(1)
  })
})
