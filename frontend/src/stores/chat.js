/*
 * 对话状态。历史在前端持有，每次把全部历史与当前购物车一起发上去。
 * 见 ADR-0008。购物车不在这里算，对话接口返回什么就是什么。
 *
 * 焦点（focus）也由这里持有：上一轮结束时注意力停在哪，下一轮原样带回去。
 * 只存不判，判断在服务端，见 ADR-0009。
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
  /** 上一轮焦点，形状 { item_id, key, qty }，首轮为 null。 */
  const focus = ref(null)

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
      plan: null,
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
        spec: line.spec,
        combo_id: line.combo_id || null
      }))
      const data = await sendChat(content, prior, payload, focus.value)
      slot.text = data.reply
      slot.summary = data.summary
      slot.actions = data.actions || []
      slot.plan = data.plan || null
      slot.degraded = data.degraded
      slot.pending = false
      focus.value = data.focus || null
      cart.adopt(data.cart, data.totals)
      // type 为 ask 的记录是「顾客在提问、动作没执行」，属于服务端内部诊断，
      // 顾客只是问了一句，不该看到底部弹一条被拒提示。
      const rejected = (data.rejected || []).find((row) => row.type !== 'ask')
      if (rejected) {
        cart.notice = rejected.message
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
    focus.value = null
  }

  return { messages, pending, history, focus, send, reset }
})
