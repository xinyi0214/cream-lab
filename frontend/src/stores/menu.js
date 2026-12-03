/* 菜单数据。进程内只取一次，失败可重试。 */

import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { fetchMenu } from '../api/client'

export const useMenuStore = defineStore('menu', () => {
  const categories = ref([])
  const items = ref([])
  const loading = ref(false)
  const error = ref('')
  const activeCat = ref('')

  const currentItems = computed(() =>
    activeCat.value ? items.value.filter((item) => item.cat === activeCat.value) : items.value
  )

  const activeCategory = computed(() =>
    categories.value.find((cat) => cat.id === activeCat.value) || null
  )

  async function load() {
    loading.value = true
    error.value = ''
    try {
      const data = await fetchMenu()
      categories.value = data.categories
      items.value = data.items
      if (!activeCat.value && data.categories.length) {
        activeCat.value = data.categories[0].id
      }
    } catch (err) {
      error.value = err.message || '菜单加载失败'
    } finally {
      loading.value = false
    }
  }

  function pickCategory(id) {
    activeCat.value = id
  }

  function findItem(id) {
    return items.value.find((item) => item.id === id) || null
  }

  function categoryIcon(catId) {
    const cat = categories.value.find((row) => row.id === catId)
    return cat ? cat.icon : 'cake'
  }

  return {
    categories,
    items,
    loading,
    error,
    activeCat,
    currentItems,
    activeCategory,
    load,
    pickCategory,
    findItem,
    categoryIcon
  }
})
