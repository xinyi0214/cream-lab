import { describe, expect, it } from 'vitest'
import { isAdminPath } from './appForPath'

describe('路径隔离', () => {
  it('后台路径挂后台', () => {
    expect(isAdminPath('/admin')).toBe(true)
    expect(isAdminPath('/admin/')).toBe(true)
    expect(isAdminPath('/admin/stock')).toBe(true)
  })

  it('顾客路径不挂后台', () => {
    expect(isAdminPath('/')).toBe(false)
    expect(isAdminPath('/menu')).toBe(false)
    expect(isAdminPath('/administrator')).toBe(false)
    expect(isAdminPath('')).toBe(false)
  })
})
