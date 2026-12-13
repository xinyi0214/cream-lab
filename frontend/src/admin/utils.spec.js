import { describe, expect, it } from 'vitest'
import {
  blankCombo,
  blankItem,
  describeSpecKey,
  splitTags,
  toComboPayload,
  toItemPayload,
  validateCombo,
  validateItem
} from './utils'

const draft = () => ({
  ...blankItem('cake'),
  name: ' 新蛋糕 ',
  price: '28',
  base_kcal: '320',
  stock: '8',
  tags: '招牌，低糖',
  specs: [{
    key: 'size',
    label: '杯型',
    type: 'single',
    default: '小杯',
    max: null,
    options: [
      { label: '小杯', delta: '0', kcal_delta: '0' },
      { label: '大杯', delta: '3', kcal_delta: '90' }
    ]
  }]
})

describe('后台表单转换', () => {
  it('字符串数字转成数值，规格保留热量增减', () => {
    const payload = toItemPayload(draft())
    expect(payload.name).toBe('新蛋糕')
    expect(payload.price).toBe(28)
    expect(payload.base_kcal).toBe(320)
    expect(payload.stock).toBe(8)
    expect(payload.specs[0].options[1]).toEqual({ label: '大杯', delta: 3, kcal_delta: 90 })
    expect(payload.image).toBeUndefined()
  })

  it('标签按中英文逗号和顿号切开', () => {
    expect(splitTags('招牌，低糖, 新品、限量')).toEqual(['招牌', '低糖', '新品', '限量'])
  })

  it('空名和负库存会被拦下', () => {
    expect(validateItem(draft())).toBe('')
    expect(validateItem({ ...draft(), name: '  ' })).toBe('商品名不能空')
    expect(validateItem({ ...draft(), stock: '-1' })).toBe('库存不能是负数')
    expect(validateItem({ ...draft(), cat: '' })).toBe('先选分类')
  })

  it('规格选项没填名字会被拦下', () => {
    const bad = draft()
    bad.specs[0].options[0].label = ''
    expect(validateItem(bad)).toBe('杯型 有选项没填名字')
  })

  it('库存指纹翻成能读的中文', () => {
    expect(describeSpecKey('')).toBe('默认库存')
    expect(describeSpecKey('size:小杯|sweet:少糖+去冰')).toBe('size：小杯 · sweet：少糖、去冰')
  })

  it('套餐至少一样商品，数量要正数', () => {
    const combo = { ...blankCombo(), name: '下午茶', items: [{ item_id: 'c01', qty: 2 }] }
    expect(validateCombo(combo)).toBe('')
    expect(validateCombo({ ...combo, items: [] })).toBe('套餐里至少放一样商品')
    expect(validateCombo({ ...combo, items: [{ item_id: 'c01', qty: 0 }] })).toBe('套餐里每样至少一份')
    expect(toComboPayload(combo).items).toEqual([{ item_id: 'c01', qty: 2 }])
  })
})
