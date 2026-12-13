import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import * as api from '../api/admin'
import { useAdminStore } from './admin'

vi.mock('../api/admin', () => ({
  adminStatus: vi.fn()
}))

let saved

beforeEach(() => {
  saved = new Map()
  globalThis.sessionStorage = {
    getItem: (key) => (saved.has(key) ? saved.get(key) : null),
    setItem: (key, value) => saved.set(key, String(value)),
    removeItem: (key) => saved.delete(key)
  }
  setActivePinia(createPinia())
  vi.clearAllMocks()
})

describe('后台登录态', () => {
  it('验过口令才算出登录态，口令存 sessionStorage', async () => {
    api.adminStatus.mockResolvedValue({ enabled: true, uploaded: 3 })
    const store = useAdminStore()
    const ok = await store.enter('  secret  ')
    expect(ok).toBe(true)
    expect(store.active).toBe(true)
    expect(store.token).toBe('secret')
    expect(saved.get('naito.admin.token')).toBe('secret')
    expect(store.uploaded).toBe(3)
  })

  it('空口令和错误口令都不进门', async () => {
    const store = useAdminStore()
    expect(await store.enter('  ')).toBe(false)
    expect(store.error).toBe('先输口令')
    expect(api.adminStatus).not.toHaveBeenCalled()

    api.adminStatus.mockRejectedValueOnce(new Error('口令不对'))
    expect(await store.enter('bad')).toBe(false)
    expect(store.active).toBe(false)
    expect(saved.has('naito.admin.token')).toBe(false)
  })

  it('恢复登录态要重新验一次，验不过就清掉本地口令', async () => {
    saved.set('naito.admin.token', 'old')
    const store = useAdminStore()
    expect(store.active).toBe(false)
    api.adminStatus.mockRejectedValueOnce(new Error('口令不对'))
    expect(await store.resume()).toBe(false)
    expect(store.token).toBe('')
    expect(saved.has('naito.admin.token')).toBe(false)
  })

  it('退出清掉口令和提示', async () => {
    api.adminStatus.mockResolvedValue({ enabled: true, uploaded: 0 })
    const store = useAdminStore()
    await store.enter('secret')
    store.exit()
    expect(store.active).toBe(false)
    expect(store.token).toBe('')
    expect(store.notice).toBe('')
    expect(saved.has('naito.admin.token')).toBe(false)
  })
})
