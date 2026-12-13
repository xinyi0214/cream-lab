import { describe, expect, it } from 'vitest'
import { isSoldOut, kcalFor, stockFor } from './nutrition'

const item = {
  base_kcal: 320,
  specs: [
    {
      key: 'size',
      type: 'single',
      options: [
        { label: '小杯', kcal_delta: 0 },
        { label: '大杯', kcal_delta: 90 }
      ]
    },
    {
      key: 'addon',
      type: 'multi',
      options: [
        { label: '奶油', kcal_delta: 40 },
        { label: '坚果碎', kcal_delta: 60 }
      ]
    }
  ],
  stock: {
    default: 8,
    specs: {
      // 后端指纹键排序，addon 在 size 前
      'addon:奶油|size:大杯': 2
    }
  }
}

describe('热量计算', () => {
  it('基础值加选中规格增减', () => {
    expect(kcalFor(item, { size: ['小杯'], addon: [] })).toBe(320)
    expect(kcalFor(item, { size: ['大杯'], addon: [] })).toBe(410)
    expect(kcalFor(item, { size: ['小杯'], addon: ['奶油', '坚果碎'] })).toBe(420)
  })

  it('没配热量和空值都安全', () => {
    expect(kcalFor(null, {})).toBe(0)
    expect(kcalFor({ base_kcal: '100', specs: [] }, {})).toBe(100)
    expect(kcalFor(item, null)).toBe(320)
  })
})

describe('库存查询', () => {
  it('先查具体规格行，回退默认行', () => {
    expect(stockFor(item, { size: ['小杯'], addon: [] })).toBe(8)
    expect(stockFor(item, { size: ['大杯'], addon: [] })).toBe(8)
    expect(stockFor(item, { size: ['大杯'], addon: ['奶油'] })).toBe(2)
  })

  it('具体行优先级高于默认行', () => {
    // 大杯加奶油有专属行 2，应取专属行而不是默认 8
    expect(stockFor(item, { size: ['大杯'], addon: ['奶油'] })).toBe(2)
  })

  it('没有库存记录返回 0', () => {
    expect(stockFor({ base_kcal: 0, stock: {} }, {})).toBe(0)
    expect(stockFor({}, {})).toBe(0)
  })
})

describe('售罄判断', () => {
  it('库存为零售罄', () => {
    expect(isSoldOut({ ...item, stock: { default: 0, specs: {} } }, { size: ['小杯'] })).toBe(true)
    expect(isSoldOut(item, { size: ['小杯'], addon: [] })).toBe(false)
  })
})
