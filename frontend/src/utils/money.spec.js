import { describe, expect, it } from 'vitest'
import { formatMoney } from './money'

describe('formatMoney', () => {
  it('整数不带小数位', () => {
    expect(formatMoney(32)).toBe('¥32')
    expect(formatMoney(0)).toBe('¥0')
  })

  it('非整数补满两位', () => {
    expect(formatMoney(32.5)).toBe('¥32.50')
    expect(formatMoney(0.1 + 0.2)).toBe('¥0.30')
  })

  it('字符串数字也能格式化，后端偶尔给字符串', () => {
    expect(formatMoney('18')).toBe('¥18')
    expect(formatMoney('9.9')).toBe('¥9.90')
  })

  it('null 与 undefined 都算 0，不出现 NaN', () => {
    expect(formatMoney(null)).toBe('¥0')
    expect(formatMoney(undefined)).toBe('¥0')
    expect(formatMoney('')).toBe('¥0')
  })
})
