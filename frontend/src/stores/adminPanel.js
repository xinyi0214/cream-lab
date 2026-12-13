/* 后台数据。商品编辑后统一重取一次，避免前端状态和后端写回的文件对不上。 */

import { defineStore } from 'pinia'
import { ref } from 'vue'
import {
  addCombo,
  addMenuItem,
  editCombo,
  editMenuItem,
  fetchAdminMenu,
  fetchStock,
  removeOneImage,
  resetImage,
  setComboActive,
  setItemActive,
  setPrimaryImage,
  updateStock,
  uploadImage
} from '../api/admin'

export const useAdminPanelStore = defineStore('adminPanel', () => {
  const categories = ref([])
  const items = ref([])
  const combos = ref([])
  const stockRows = ref([])
  const loading = ref(false)
  const busy = ref(false)
  const error = ref('')
  const notice = ref('')

  async function load(token) {
    loading.value = true
    error.value = ''
    try {
      const [menu, stock] = await Promise.all([fetchAdminMenu(token), fetchStock(token)])
      categories.value = menu.categories || []
      items.value = menu.items || []
      combos.value = menu.combos || []
      stockRows.value = stock.rows || []
      return true
    } catch (err) {
      error.value = err.message || '后台数据加载失败'
      return false
    } finally {
      loading.value = false
    }
  }

  /** 所有写操作走这一条：失败不刷数据，成功后重取并给一句人话。 */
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

  function saveItem(itemId, data, token) {
    const action = itemId
      ? () => editMenuItem(itemId, data, token)
      : () => addMenuItem(data, token)
    return commit(action, token, itemId ? '商品已保存' : '商品已上架')
  }

  function toggleItem(itemId, active, token) {
    return commit(() => setItemActive(itemId, active, token), token,
      active ? '已上架' : '已下架')
  }

  function saveCombo(comboId, data, token) {
    const action = comboId
      ? () => editCombo(comboId, data, token)
      : () => addCombo(data, token)
    return commit(action, token, comboId ? '套餐已保存' : '套餐已上架')
  }

  function toggleCombo(comboId, active, token) {
    return commit(() => setComboActive(comboId, active, token), token,
      active ? '套餐已上架' : '套餐已下架')
  }

  async function saveStock(itemId, specKey, qty, token) {
    const ok = await commit(() => updateStock(itemId, specKey, qty, token), token, '库存已保存')
    return ok
  }

  async function swapImage(itemId, file, token) {
    return commit(() => uploadImage(itemId, file, token), token, '图片已保存')
  }

  /** 追加一张图。多图商品在这里越传越多，删单张或清空走下面两条。 */
  async function addImage(itemId, file, token) {
    return commit(() => uploadImage(itemId, file, token), token, '图片已加上')
  }

  async function removeImage(itemId, url, token) {
    return commit(() => removeOneImage(itemId, url, token), token, '这张已删掉')
  }

  async function makePrimary(itemId, url, token) {
    return commit(() => setPrimaryImage(itemId, url, token), token, '主图已换')
  }

  async function clearImage(itemId, token) {
    return commit(() => resetImage(itemId, token), token, '已退回占位图')
  }

  function rowsFor(itemId) {
    return stockRows.value.filter((row) => row.item_id === itemId)
  }

  function defaultQty(itemId) {
    const row = stockRows.value.find((r) => r.item_id === itemId && !r.spec_key)
    return row ? row.qty : null
  }

  function clearNotice() {
    notice.value = ''
    error.value = ''
  }

  return {
    categories,
    items,
    combos,
    stockRows,
    loading,
    busy,
    error,
    notice,
    load,
    saveItem,
    toggleItem,
    saveCombo,
    toggleCombo,
    saveStock,
    swapImage,
    addImage,
    removeImage,
    makePrimary,
    clearImage,
    rowsFor,
    defaultQty,
    clearNotice
  }
})
