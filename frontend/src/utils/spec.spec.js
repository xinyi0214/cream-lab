import { describe, expect, it } from 'vitest'
import { cloneSpec, defaultSpec, formatSpec, specKey } from './spec'

/** 一个带单选与多选的真实商品，字段照抄 menu.json 的提拉米苏。 */
const tiramisu = {
  id: 'c01',
  specs: [
    {
      key: 'sweet',
      type: 'single',
      options: [{ label: '标准' }, { label: '少糖' }],
      default: '标准'
    },
    {
      key: 'addon',
      type: 'multi',
      options: [{ label: '奶油' }, { label: '可可粉' }],
      max: 2
    }
  ]
}

describe('defaultSpec', () => {
  it('单选取 default，多选取空数组', () => {
    expect(defaultSpec(tiramisu)).toEqual({ sweet: ['标准'], addon: [] })
  })

  it('没有 default 时取第一个选项', () => {
    const item = {
      specs: [{ key: 'temp', type: 'single', options: [{ label: '冰' }, { label: '热' }] }]
    }
    expect(defaultSpec(item).temp).toEqual(['冰'])
  })

  it('没有规格的商品返回空对象，不抛错', () => {
    expect(defaultSpec({ id: 'x' })).toEqual({})
  })
})

describe('specKey', () => {
  it('键顺序不同，指纹相同', () => {
    const a = specKey('c01', { sweet: ['标准'], addon: [] })
    const b = specKey('c01', { addon: [], sweet: ['标准'] })
    expect(a).toBe(b)
  })

  it('多选的值顺序不同，指纹也相同', () => {
    const a = specKey('c01', { addon: ['奶油', '可可粉'] })
    const b = specKey('c01', { addon: ['可可粉', '奶油'] })
    expect(a).toBe(b)
  })

  it('商品不同，指纹必须不同，否则会被错误合并', () => {
    expect(specKey('c01', { sweet: ['标准'] })).not.toBe(specKey('c02', { sweet: ['标准'] }))
  })

  it('指纹格式稳定，后端与前端算出来要对得上', () => {
    expect(specKey('c01', { sweet: ['标准'], addon: [] })).toBe('c01|addon:|sweet:标准')
  })
})

describe('formatSpec', () => {
  it('null 与 undefined 返回空串，不崩', () => {
    expect(formatSpec(null)).toBe('')
    expect(formatSpec(undefined)).toBe('')
  })

  it('空的多选组不占位，不会出现多余的分隔符', () => {
    expect(formatSpec({ sweet: ['标准'], addon: [] })).toBe('标准')
  })

  it('多组之间用中点连，多选内部用加号连', () => {
    expect(formatSpec({ sweet: ['少糖'], addon: ['奶油', '坚果碎'] })).toBe('少糖 · 奶油+坚果碎')
  })
})

describe('cloneSpec', () => {
  it('内容相等但不是同一个对象', () => {
    const original = { sweet: ['标准'], addon: [] }
    const copy = cloneSpec(original)
    expect(copy).toEqual(original)
    expect(copy).not.toBe(original)
    expect(copy.addon).not.toBe(original.addon)
  })

  it('改副本不影响原对象，弹层里改规格不该动到购物车', () => {
    const original = { sweet: ['标准'], addon: [] }
    const copy = cloneSpec(original)
    copy.addon.push('奶油')
    copy.sweet[0] = '少糖'
    expect(original).toEqual({ sweet: ['标准'], addon: [] })
  })
})
