import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import * as api from '../api/admin'
import { useAdminReviewStore } from './adminReviews'

vi.mock('../api/admin', () => ({
  fetchReviews: vi.fn(),
  replyReview: vi.fn(),
  deleteReview: vi.fn()
}))

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
})

describe('后台评价', () => {
  it('按筛选条件读评价', async () => {
    api.fetchReviews.mockResolvedValue({ rows: [{ id: 1, rating: 5 }] })
    const store = useAdminReviewStore()
    store.setFilter('c01')
    expect(await store.load('t')).toBe(true)
    expect(api.fetchReviews).toHaveBeenCalledWith('t', 'c01')
    expect(store.rows).toHaveLength(1)
  })

  it('回复后重取一次并给提示', async () => {
    api.fetchReviews.mockResolvedValue({ rows: [] })
    api.replyReview.mockResolvedValue({ id: 1, reply: '收到' })
    const store = useAdminReviewStore()
    expect(await store.reply(1, '收到', 't')).toBe(true)
    expect(api.replyReview).toHaveBeenCalledWith(1, '收到', 't')
    expect(store.notice).toBe('回复好了')
    // 一次重取
    expect(api.fetchReviews).toHaveBeenCalledTimes(1)
  })

  it('撤回复给另一句提示', async () => {
    api.fetchReviews.mockResolvedValue({ rows: [] })
    api.replyReview.mockResolvedValue({ id: 1, reply: '' })
    const store = useAdminReviewStore()
    await store.reply(1, '', 't')
    expect(store.notice).toBe('回复已撤掉')
  })

  it('删除失败时留住错误、不刷数据', async () => {
    api.deleteReview.mockRejectedValue(new Error('这条评价不在了'))
    const store = useAdminReviewStore()
    expect(await store.remove(9, 't')).toBe(false)
    expect(store.error).toBe('这条评价不在了')
    expect(api.fetchReviews).not.toHaveBeenCalled()
  })
})
