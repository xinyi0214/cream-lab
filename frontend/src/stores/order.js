/*
 * 下单状态。下单成功后购物车清空、对话重置，因为它们属于上一笔交易。
 * 服务端返回的金额与单号是唯一真相，前端不参与算。
 */

import { defineStore } from 'pinia'
import { ref } from 'vue'
import { placeOrder } from '../api/client'
import { useCartStore } from './cart'
import { useChatStore } from './chat'

export const useOrderStore = defineStore('order', () => {
  const cart = useCartStore()
  const chat = useChatStore()

  const order = ref(null)
  const placing = ref(false)
  const error = ref('')

  async function submit(dining, remark) {
    if (placing.value || !cart.count) return null
    placing.value = true
    error.value = ''
    try {
      const payload = cart.lines.map((line) => ({
        item_id: line.item_id,
        qty: line.qty,
        spec: line.spec
      }))
      const data = await placeOrder(payload, dining, (remark || '').trim())
      order.value = data
      cart.adopt([], { count: 0, total: 0 })
      chat.reset()
      return data
    } catch (err) {
      error.value = err.message || '下单没成功，再试一次'
      return null
    } finally {
      placing.value = false
    }
  }

  function reset() {
    order.value = null
    error.value = ''
  }

  return { order, placing, error, submit, reset }
})
