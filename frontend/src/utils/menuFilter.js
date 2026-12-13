/* 菜单过滤与排序的纯函数。搜索命中和售罄排后都在这，不碰 DOM，可单测。 */

import { isSoldOut } from './nutrition'

/**
 * 按搜索词过滤商品：命中名字或标签。空串返回全部。
 * 名字命中的排在标签命中的前面，名字命中的按匹配位置靠前优先。
 */
export function filterByQuery(items, query) {
  const q = (query || '').trim().toLowerCase()
  if (!q) return items
  return items
    .map((item) => {
      const name = (item.name || '').toLowerCase()
      const tags = (item.tags || []).map((tag) => String(tag).toLowerCase())
      const nameHit = name.includes(q)
      const tagHit = tags.some((tag) => tag.includes(q))
      if (!nameHit && !tagHit) return null
      return {
        item,
        nameHit,
        rank: nameHit ? name.indexOf(q) : Infinity
      }
    })
    .filter(Boolean)
    .sort((a, b) => {
      if (a.nameHit !== b.nameHit) return a.nameHit ? -1 : 1
      return a.rank - b.rank
    })
    .map((entry) => entry.item)
}

/** 售罄商品排到列表最后，在架商品保持原顺序。 */
export function soldOutLast(items) {
  const inStock = items.filter((item) => !isSoldOut(item))
  const sold = items.filter((item) => isSoldOut(item))
  return [...inStock, ...sold]
}

/** 组合搜索和售罄排后，返回最终展示顺序。 */
export function arrange(items, query) {
  return soldOutLast(filterByQuery(items, query))
}
