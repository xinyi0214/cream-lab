import { describe, expect, it } from 'vitest'
import { galleryShots, pendingReviews, reviewDate, reviewDrafts } from './review'

describe('评价草稿', () => {
  it('同一商品多个规格行只出一行', () => {
    const order = {
      order_no: 'CY202612130001',
      items: [
        { item_id: 'c01', name: '提拉米苏' },
        { item_id: 'c01', name: '提拉米苏' },
        { item_id: 'c02', name: '草莓千层' }
      ]
    }
    const rows = reviewDrafts(order)
    expect(rows.map((row) => row.item_id)).toEqual(['c01', 'c02'])
    expect(rows[0].rating).toBe(0)
    expect(rows[0].done).toBe(false)
  })

  it('没有订单给空数组', () => {
    expect(reviewDrafts(null)).toEqual([])
    expect(reviewDrafts({})).toEqual([])
    expect(reviewDrafts({ items: [] })).toEqual([])
  })

  it('只收打了星且没提交完的', () => {
    const drafts = [
      { item_id: 'a', rating: 0, done: false },
      { item_id: 'b', rating: 4, done: false },
      { item_id: 'c', rating: 5, done: true }
    ]
    expect(pendingReviews(drafts).map((row) => row.item_id)).toEqual(['b'])
  })
})

describe('商品画廊', () => {
  it('多图直接返回 images', () => {
    expect(galleryShots({ images: ['a.webp', 'b.webp'], image: 'a.webp' }))
      .toEqual(['a.webp', 'b.webp'])
  })

  it('没有 images 时退回单图', () => {
    expect(galleryShots({ image: 'a.webp' })).toEqual(['a.webp'])
  })

  it('什么都没有给空数组，前端走线稿', () => {
    expect(galleryShots(null)).toEqual([])
    expect(galleryShots({})).toEqual([])
    expect(galleryShots({ images: [] })).toEqual([])
  })
})

describe('评价日期', () => {
  it('截到天', () => {
    expect(reviewDate('2026-12-13T20:45:00')).toBe('2026-12-13')
  })

  it('坏值原样返回，不显示 Invalid Date', () => {
    expect(reviewDate('不是日期')).toBe('不是日期')
    expect(reviewDate('')).toBe('')
  })
})
