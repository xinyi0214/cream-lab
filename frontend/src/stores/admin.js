/*
 * 后台登录态。口令只存 sessionStorage，关掉标签页就清掉，不落 localStorage。
 * 这里只管验口令和开关，真正的门在服务端：每个后台请求都带口令再验一次。
 */

import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { adminStatus } from '../api/admin'

const KEY = 'naito.admin.token'

export const useAdminStore = defineStore('admin', () => {
  const token = ref(sessionStorage.getItem(KEY) || '')
  const on = ref(false)
  const busy = ref(false)
  const error = ref('')
  const notice = ref('')
  const uploaded = ref(0)

  const active = computed(() => on.value && !!token.value)

  /** 刷新后如果手里还留着上次的口令，先验一次再恢复界面。 */
  async function resume() {
    if (!token.value || on.value) return false
    try {
      const data = await adminStatus(token.value)
      uploaded.value = data.uploaded || 0
      on.value = true
      return true
    } catch {
      token.value = ''
      sessionStorage.removeItem(KEY)
      return false
    }
  }

  async function enter(input) {
    const value = (input || '').trim()
    if (!value) {
      error.value = '先输口令'
      return false
    }
    busy.value = true
    error.value = ''
    try {
      const data = await adminStatus(value)
      token.value = value
      sessionStorage.setItem(KEY, value)
      uploaded.value = data.uploaded || 0
      on.value = true
      notice.value = '后台已登录'
      return true
    } catch (err) {
      error.value = err.message || '口令不对'
      return false
    } finally {
      busy.value = false
    }
  }

  function exit() {
    on.value = false
    token.value = ''
    sessionStorage.removeItem(KEY)
    error.value = ''
    notice.value = ''
    uploaded.value = 0
  }

  function clearNotice() {
    notice.value = ''
    error.value = ''
  }

  return { token, on, busy, error, notice, uploaded, active, resume, enter, exit, clearNotice }
})
