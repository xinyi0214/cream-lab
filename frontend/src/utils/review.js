/* 评价与画廊的纯逻辑。抽出来是为了能单测，组件里不再重复实现一遍。 */

/**
 * 订单转评价草稿。同一商品可能有多个规格行，评价按商品算，去重成一行。
 * 星级默认 0 表示还没打，提交时只收 rating 大于 0 的。
 */
export function reviewDrafts(order) {
  if (!order) return []
  const seen = new Set()
  const rows = []
  for (const line of order.items || []) {
    if (seen.has(line.item_id)) continue
    seen.add(line.item_id)
    rows.push({
      item_id: line.item_id,
      name: line.name,
      rating: 0,
      content: '',
      picked: [],
      done: false
    })
  }
  return rows
}

/** 只有打了星、还没提交完的才进提交队列。 */
export function pendingReviews(drafts) {
  return (drafts || []).filter((draft) => draft.rating > 0 && !draft.done)
}

/** 商品画廊图片。多图用 images，单图老数据退回 image，都没有返回空数组走线稿。 */
export function galleryShots(item) {
  const list = item?.images || []
  if (list.length) return list
  return item?.image ? [item.image] : []
}

/** 评价日期只显示到天，够顾客判断新旧。 */
export function reviewDate(value) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value || ''
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${month}-${day}`
}
