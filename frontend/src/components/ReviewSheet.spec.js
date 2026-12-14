// @vitest-environment jsdom
import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import ReviewSheet from './ReviewSheet.vue'

/*
 * 评价弹层。断的是规则不是样式：
 * 同一商品多个规格只评一次、必须打星才能交、提交带的是哪几个字段。
 */
vi.mock('../api/client', () => ({
  writeReview: vi.fn(),
  uploadReviewImage: vi.fn()
}))

const { writeReview, uploadReviewImage } = await import('../api/client')

const ORDER = {
  order_no: 'CY202612140001',
  items: [
    { item_id: 'c01', name: '提拉米苏', qty: 1 },
    { item_id: 'c01', name: '提拉米苏', qty: 2 },
    { item_id: 'd01', name: '美式', qty: 1 }
  ]
}

beforeEach(() => {
  writeReview.mockResolvedValue({ id: 7 })
  uploadReviewImage.mockResolvedValue({})
})

function mountSheet() {
  return mount(ReviewSheet, { props: { order: ORDER } })
}

describe('ReviewSheet', () => {
  it('同一商品多个规格只出一行', () => {
    const wrapper = mountSheet()
    const names = wrapper.findAll('.row .name').map((node) => node.text())
    expect(names).toEqual(['提拉米苏', '美式'])
  })

  it('没打星就不显示输入框，打星后出现', async () => {
    const wrapper = mountSheet()
    expect(wrapper.find('.text').exists()).toBe(false)
    await wrapper.findAll('.row')[0].findAll('.star')[3].trigger('click')
    expect(wrapper.find('.text').exists()).toBe(true)
  })

  it('再点同一颗星就撤销，输入框跟着收起', async () => {
    const wrapper = mountSheet()
    const stars = wrapper.findAll('.row')[0].findAll('.star')
    await stars[3].trigger('click')
    await stars[3].trigger('click')
    expect(wrapper.find('.text').exists()).toBe(false)
  })

  it('一个星都没打时提交按钮禁用，也不调接口', async () => {
    const wrapper = mountSheet()
    const submit = wrapper.find('.primary')
    expect(submit.attributes('disabled')).toBeDefined()
    await submit.trigger('click')
    expect(writeReview).not.toHaveBeenCalled()
  })

  it('打星提交后按商品逐个写评价，并抛 done', async () => {
    const wrapper = mountSheet()
    await wrapper.findAll('.row')[0].findAll('.star')[4].trigger('click')
    await wrapper.find('.text').setValue('奶油很轻')
    await wrapper.find('.primary').trigger('click')
    await vi.waitFor(() => expect(wrapper.emitted('done')).toBeTruthy())

    expect(writeReview).toHaveBeenCalledTimes(1)
    expect(writeReview).toHaveBeenCalledWith({
      order_no: 'CY202612140001',
      item_id: 'c01',
      rating: 5,
      content: '奶油很轻'
    })
    expect(uploadReviewImage).not.toHaveBeenCalled()
  })

  it('写评价失败时留在原地显示原因，不抛 done', async () => {
    writeReview.mockRejectedValue(new Error('网络不太好'))
    const wrapper = mountSheet()
    await wrapper.findAll('.row')[0].findAll('.star')[4].trigger('click')
    await wrapper.find('.primary').trigger('click')
    await vi.waitFor(() => expect(wrapper.find('.err').exists()).toBe(true))
    expect(wrapper.find('.err').text()).toBe('网络不太好')
    expect(wrapper.emitted('done')).toBeUndefined()
  })

  it('关闭按钮抛 close', async () => {
    const wrapper = mountSheet()
    await wrapper.find('.x').trigger('click')
    expect(wrapper.emitted('close')).toHaveLength(1)
  })
})
