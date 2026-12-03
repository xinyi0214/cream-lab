/*
 * 购物车。前端是真相源，M2 之后服务端每轮返回全量覆盖。
 * 组件不许自己存购物车数据，只能读这里。
 */

import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { cloneSpec, formatSpec, specKey } from '../utils/spec'
import { unitPrice } from '../utils/price'

export const useCartStore = defineStore('cart', () => {
  /** 行结构：key, itemId, name, unit, qty, unitPrice, spec */
  const lines = ref([])

  const count = computed(() => lines.value.reduce((sum, line) => sum + line.qty, 0))
  const total = computed(() =>
    Math.round(lines.value.reduce((sum, line) => sum + line.qty * line.unitPrice, 0) * 100) / 100
  )
  const isEmpty = computed(() => lines.value.length === 0)

  function add(item, spec, qty = 1) {
    const chosen = cloneSpec(spec)
    const key = specKey(item.id, chosen)
    const exist = lines.value.find((line) => line.key === key)
    if (exist) {
      exist.qty += qty
      return
    }
    lines.value.push({
      key,
      itemId: item.id,
      name: item.name,
      unit: item.unit,
      qty,
      unitPrice: unitPrice(item, chosen),
      spec: chosen,
      specText: formatSpec(chosen)
    })
  }

  function changeQty(key, delta) {
    const line = lines.value.find((row) => row.key === key)
    if (!line) return
    line.qty += delta
    if (line.qty <= 0) {
      remove(key)
    }
  }

  function remove(key) {
    lines.value = lines.value.filter((line) => line.key !== key)
  }

  function clear() {
    lines.value = []
  }

  return { lines, count, total, isEmpty, add, changeQty, remove, clear }
})
