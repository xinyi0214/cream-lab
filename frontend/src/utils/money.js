/* 只负责把服务端给的数字格式化，不做任何运算。 */

export function formatMoney(value) {
  const num = Number(value) || 0
  return Number.isInteger(num) ? `¥${num}` : `¥${num.toFixed(2)}`
}
