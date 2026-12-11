/*
 * 管理入口。口令存 sessionStorage，关掉标签页就清掉了，不落 localStorage。
 * 这里只管口令、开关与上传动作，不碰菜单数据，换完图让 menu store 自己去重取。
 *
 * 为什么前端也存一份开关：后端每次都验口令，前端这份只决定「显不显示按钮」，
 * 真正的门在服务端。前端藏起来的东西从来不算权限。
 */

import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { adminStatus, resetImage, uploadImage } from '../api/client'
import { useMenuStore } from './menu'

const KEY = 'naito.admin.token'

export const useAdminStore = defineStore('admin', () => {
  const menu = useMenuStore()

  const token = ref(sessionStorage.getItem(KEY) || '')
  const on = ref(false)
  const busy = ref(false)
  const error = ref('')
  const notice = ref('')

  /** 只在口令验过、且开关打开时算管理模式。 */
  const active = computed(() => on.value && !!token.value)

  /**
   * 刷新后恢复管理模式。手里还留着上次的口令就先问一次服务端，
   * 验过才把按钮放出来，改了口令或换了人的时候不会假装还是管理员。
   */
  async function resume() {
    if (!token.value || on.value) return
    try {
      await adminStatus(token.value)
      on.value = true
    } catch {
      token.value = ''
      sessionStorage.removeItem(KEY)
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
      on.value = true
      notice.value = `管理模式已开，已经换过 ${data.uploaded} 张图`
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
  }

  /** 传图。成功后重取菜单，卡片当场换图；服务端换了文件名，浏览器不会拿旧缓存。 */
  async function swap(itemId, file) {
    busy.value = true
    error.value = ''
    try {
      await uploadImage(itemId, file, token.value)
      await menu.load()
      notice.value = '换好了'
      return true
    } catch (err) {
      error.value = err.message || '上传失败'
      return false
    } finally {
      busy.value = false
    }
  }

  async function reset(itemId) {
    busy.value = true
    error.value = ''
    try {
      await resetImage(itemId, token.value)
      await menu.load()
      notice.value = '已经退回线稿'
      return true
    } catch (err) {
      error.value = err.message || '撤回失败'
      return false
    } finally {
      busy.value = false
    }
  }

  function clearNotice() {
    notice.value = ''
    error.value = ''
  }

  return { token, on, busy, error, notice, active, resume, enter, exit, swap, reset, clearNotice }
})
