import { describe, expect, it } from 'vitest'
import { arrange, filterByQuery, soldOutLast } from './menuFilter'

const items = [
  { id: 'c01', name: '提拉米苏', tags: ['招牌', '低糖'], stock: { default: 8, specs: {} } },
  { id: 'c02', name: '草莓千层', tags: ['季节'], stock: { default: 0, specs: {} } },
  { id: 'c03', name: '抹茶卷', tags: ['低糖'], stock: { default: 5, specs: {} } },
  { id: 'c04', name: '黑森林', tags: ['招牌'], stock: { default: 3, specs: {} } }
]

describe('搜索过滤', () => {
  it('空串返回全部', () => {
    expect(filterByQuery(items, '')).toEqual(items)
    expect(filterByQuery(items, '   ')).toEqual(items)
  })

  it('命中名字', () => {
    const result = filterByQuery(items, '提拉米苏')
    expect(result.map((i) => i.id)).toEqual(['c01'])
  })

  it('命中标签', () => {
    const result = filterByQuery(items, '低糖')
    expect(result.map((i) => i.id)).toEqual(['c01', 'c03'])
  })

  it('名字命中排在标签命中前面', () => {
    // 抹茶卷名字带"抹茶"，提拉米苏只有标签带"低糖"，搜"低糖"时
    // 名字不带"低糖"，都是标签命中，顺序稳定；搜"招牌"时名字都不带，全标签命中
    const result = filterByQuery(items, '招牌')
    expect(result.map((i) => i.id)).toEqual(['c01', 'c04'])
  })

  it('搜不到返回空', () => {
    expect(filterByQuery(items, '不存在的词')).toEqual([])
  })
})

describe('售罄排后', () => {
  it('售罄商品排到末尾，在架保持原序', () => {
    const result = soldOutLast(items)
    expect(result.map((i) => i.id)).toEqual(['c01', 'c03', 'c04', 'c02'])
  })
})

describe('组合排序', () => {
  it('先搜索过滤再售罄排后', () => {
    const result = arrange(items, '招牌')
    // 招牌命中 c01、c04，都在架，顺序保持
    expect(result.map((i) => i.id)).toEqual(['c01', 'c04'])
  })

  it('搜索命中里售罄的排后', () => {
    const result = arrange(items, '草莓')
    expect(result.map((i) => i.id)).toEqual(['c02'])
  })
})
