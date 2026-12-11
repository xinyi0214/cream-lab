/*
 * 购物车。前端只持有服务端返回的结果，不做任何加减与算价。
 * 每次动作都是：把当前购物车和动作发给服务端，拿回全量覆盖。
 * 见 ARCHITECTURE.md 第 6 节与 ADR-0007。
 */

import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { executeCart } from '../api/client'

export const useCartStore = defineStore('cart', () => {
  /** 行结构由后端定义：key, item_id, name, unit, qty, unit_price, line_total, spec, combo_id */
  const lines = ref([])
  /** totals 由后端算：count, subtotal, discount, total */
  const totals = ref({ count: 0, subtotal: 0, discount: 0, total: 0 })
  const pending = ref(false)
  const notice = ref('')

  const count = computed(() => totals.value.count)
  const total = computed(() => totals.value.total)
  const subtotal = computed(() => totals.value.subtotal ?? totals.value.total)
  const discount = computed(() => totals.value.discount ?? 0)
  const isEmpty = computed(() => lines.value.length === 0)

  /** 动作串行执行。并发提交会各带一份旧购物车，互相覆盖。 */
  let queue = Promise.resolve()
  let depth = 0

  function apply(actions) {
    depth += 1
    pending.value = true
    queue = queue.then(async () => {
      // combo_id 必须回传，否则服务端认不出哪些行属于套餐，优惠会静默消失
      const payload = lines.value.map((line) => ({
        item_id: line.item_id,
        qty: line.qty,
        spec: line.spec,
        combo_id: line.combo_id || null
      }))
      try {
        const data = await executeCart(payload, actions)
        lines.value = data.cart
        totals.value = data.totals
        notice.value = data.rejected[0]?.message || data.warnings[0]?.message || ''
      } catch (err) {
        notice.value = err.message || '购物车操作失败'
      } finally {
        depth -= 1
        if (depth === 0) pending.value = false
      }
    })
    return queue
  }

  function add(item, spec, qty = 1) {
    return apply([{ type: 'add_item', item_id: item.id, spec, qty }])
  }

  /** 套餐只传 id，展开成哪几行由服务端决定。前端不拼套餐内容。 */
  function addCombo(comboId) {
    return apply([{ type: 'add_combo', combo_id: comboId }])
  }

  function setQty(key, qty) {
    return apply([{ type: 'set_qty', key, qty }])
  }

  function remove(key) {
    return apply([{ type: 'remove_item', key }])
  }

  function clear() {
    return apply([{ type: 'clear_cart' }])
  }

  function clearNotice() {
    notice.value = ''
  }

  /** 对话接口已经返回了重算后的全量购物车，直接接管，不再发一次请求。 */
  function adopt(nextLines, nextTotals) {
    lines.value = nextLines || []
    totals.value = nextTotals || { count: 0, subtotal: 0, discount: 0, total: 0 }
  }

  return {
    lines, totals, pending, notice,
    count, total, subtotal, discount, isEmpty,
    add, addCombo, setQty, remove, clear, clearNotice, adopt
  }
})
