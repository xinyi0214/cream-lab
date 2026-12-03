/*
 * 对话状态。历史在前端持有，每次把全部历史与当前购物车一起发上去。
 * 见 ADR-0008。购物车不在这里算，对话接口返回什么就是什么。
 */

import { defineStore } from 'pinia'
import { computed, reactive, ref } from 'vue'
import { sendChat } from '../api/client'
import { useCartStore } from './cart'

let seq = 0

export const useChatStore = defineStore('chat', () => {
  const cart = useCartStore()
  const messages = ref([])
  const pending = ref(false)

  /** 发给模型的历史：只要已完成的问答，出错的与占位的不算。 */
  const history = computed(() =>
    messages.value
      .filter((message) => !message.pending && !message.error)
      .map((message) => ({ role: message.role, content: message.text }))
  )

  async function send(text) {
    const content = (text || '').trim()
    if (!content || pending.value) return

    const prior = history.value
    messages.value.push({ id: ++seq, role: 'user', text: content, pending: false, error: '' })

    const slot = reactive({
      id: ++seq,
      role: 'assistant',
      text: '',
      summary: '',
      actions: [],
      degraded: false,
      pending: true,
      error: ''
    })
    messages.value.push(slot)
    pending.value = true

    try {
      const payload = cart.lines.map((line) => ({
        item_id: line.item_id,
        qty: line.qty,
        spec: line.spec
      }))
      const data = await sendChat(content, prior, payload)
      slot.text = data.reply
      slot.summary = data.summary
      slot.actions = data.actions || []
      slot.degraded = data.degraded
      slot.pending = false
      cart.adopt(data.cart, data.totals)
      if (data.rejected?.length) {
        cart.notice = data.rejected[0].message
      }
    } catch (err) {
      slot.pending = false
      slot.error = err.message || '对话失败'
      slot.text = '这句没能发出去。'
    } finally {
      pending.value = false
    }
  }

  function reset() {
    messages.value = []
  }

  return { messages, pending, history, send, reset }
})
