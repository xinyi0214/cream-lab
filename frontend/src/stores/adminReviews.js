/* 后台评价数据。回复、删除后统一重取一次，和商品面板一样不多留本地状态。 */

import { defineStore } from 'pinia'
import { ref } from 'vue'
import { deleteReview, fetchReviews, replyReview } from '../api/admin'

export const useAdminReviewStore = defineStore('adminReviews', () => {
  const rows = ref([])
  const loading = ref(false)
  const busy = ref(false)
  const error = ref('')
  const notice = ref('')
  const filter = ref('')

  async function load(token) {
    loading.value = true
    error.value = ''
    try {
      const data = await fetchReviews(token, filter.value)
      rows.value = data.rows || []
      return true
    } catch (err) {
      error.value = err.message || '评价没能读出来'
      return false
    } finally {
      loading.value = false
    }
  }

  /** 写操作走这一条：失败不刷数据，成功后重取并给一句人话。 */
  async function commit(action, token, message) {
    busy.value = true
    error.value = ''
    notice.value = ''
    try {
      await action()
      await load(token)
      notice.value = message
      return true
    } catch (err) {
      error.value = err.message || '操作失败'
      return false
    } finally {
      busy.value = false
    }
  }

  function reply(reviewId, text, token) {
    return commit(() => replyReview(reviewId, text, token), token,
      text ? '回复好了' : '回复已撤掉')
  }

  function remove(reviewId, token) {
    return commit(() => deleteReview(reviewId, token), token, '评价已删除')
  }

  function setFilter(value) {
    filter.value = value
  }

  function clearNotice() {
    notice.value = ''
    error.value = ''
  }

  return {
    rows,
    loading,
    busy,
    error,
    notice,
    filter,
    load,
    reply,
    remove,
    setFilter,
    clearNotice
  }
})
