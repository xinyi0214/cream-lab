/* 营养与库存的纯函数。和 spec.js 的指纹规则共用，后端 stock 服务的 spec_fingerprint 同源。 */

import { specKey } from './spec'

/**
 * 算一份商品的热量：基础值加所有选中规格选项的 kcal_delta 之和。
 * 单选组取选中那项，多选组把每一份加料都加上。没配热量的选项按 0 处理。
 */
export function kcalFor(item, spec) {
  const base = Number(item?.base_kcal) || 0
  let total = base
  const groups = item?.specs || []
  for (const group of groups) {
    const picked = (spec?.[group.key] || [])
    for (const option of group.options || []) {
      if (picked.includes(option.label)) {
        total += Number(option.kcal_delta) || 0
      }
    }
  }
  return Math.round(total)
}

/**
 * 查某件商品某个规格的库存。先找具体规格行，没有就回退默认行。
 * 返回库存数；没有库存记录返回 0，表示卖完。
 */
export function stockFor(item, spec = {}) {
  const stock = item?.stock || {}
  const defaultQty = Number(stock.default) || 0
  const rows = stock.specs || {}
  const key = specFingerprint(spec)
  if (key && Object.prototype.hasOwnProperty.call(rows, key)) {
    return Number(rows[key]) || 0
  }
  return defaultQty
}

/** 规格指纹，只取非空选择，键排序值排序，和后端 stock.spec_fingerprint 一致。 */
function specFingerprint(spec = {}) {
  const parts = Object.keys(spec)
    .filter((key) => Array.isArray(spec[key]) && spec[key].length)
    .sort()
    .map((key) => `${key}:${[...spec[key]].sort().join('+')}`)
  return parts.join('|')
}

/** 这件商品按当前规格是否售罄。 */
export function isSoldOut(item, spec = {}) {
  return stockFor(item, spec) <= 0
}
