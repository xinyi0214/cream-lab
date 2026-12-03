/* 规格工具。规格是对象不是字符串，见 ADR-0004。 */

/** 取商品的默认规格：单选组取 default，没有就取第一项；多选组为空。 */
export function defaultSpec(item) {
  const spec = {}
  for (const group of item.specs || []) {
    if (group.type === 'single') {
      spec[group.key] = [group.default || group.options[0].label]
    } else {
      spec[group.key] = []
    }
  }
  return spec
}

/**
 * 生成规格指纹，用于同款合并。
 * 键排序、值排序，保证选项顺序不同也得到同一个 key。
 */
export function specKey(itemId, spec) {
  const parts = Object.keys(spec)
    .sort()
    .map((key) => `${key}:${[...spec[key]].sort().join('+')}`)
  return `${itemId}|${parts.join('|')}`
}

/** 把规格对象转成一行可读文字，例如「少糖 · 奶油+坚果碎」。空值安全，模型给的规格可能为 null。 */
export function formatSpec(spec) {
  if (!spec) return ''
  return Object.values(spec)
    .filter((values) => Array.isArray(values) && values.length)
    .map((values) => values.join('+'))
    .join(' · ')
}

/** 复制一份规格，避免弹层里直接改动购物车里的对象。 */
export function cloneSpec(spec) {
  const copy = {}
  for (const [key, values] of Object.entries(spec)) {
    copy[key] = [...values]
  }
  return copy
}
