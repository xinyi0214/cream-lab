/*
 * 单价计算。⚠ 临时实现，只用于 M1 的展示预览。
 *
 * 规则：金额只在后端算，前端不参与。M2 落地 services/cart.py 后，
 * 这个文件整个删除，改由接口返回 unit_price。见 ARCHITECTURE.md 第 8 节待决。
 */

/** 在基础价上叠加规格与加料。 */
export function unitPrice(item, spec) {
  let price = item.price
  for (const group of item.specs || []) {
    const picked = spec[group.key] || []
    for (const option of group.options) {
      if (picked.includes(option.label)) {
        price += option.delta
      }
    }
  }
  return Math.round(price * 100) / 100
}

/** 显示用，整数不带小数，例如 ¥32 而不是 ¥32.00。 */
export function formatMoney(value) {
  return Number.isInteger(value) ? `¥${value}` : `¥${value.toFixed(2)}`
}
