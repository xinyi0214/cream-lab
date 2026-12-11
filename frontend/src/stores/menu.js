/* 菜单数据。进程内只取一次，失败可重试。 */

import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { fetchMenu } from '../api/client'

export const useMenuStore = defineStore('menu', () => {
  const categories = ref([])
  const items = ref([])
  const combos = ref([])
  const comboDiscount = ref(0.9)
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
      combos.value = data.combos || []
      comboDiscount.value = data.combo_discount ?? 0.9
      if (!activeCat.value && data.categories.length) {
        // 支持 ?cat=bake 直接落到某个分类，分享链接和截图核对都用得上
        const wanted = new URLSearchParams(window.location.search).get('cat')
        const hit = wanted && data.categories.some((cat) => cat.id === wanted)
        activeCat.value = hit ? wanted : data.categories[0].id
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

  function findCombo(id) {
    return combos.value.find((combo) => combo.id === id) || null
  }

  /** 套餐里每一样商品的详情，套餐卡要用它显示名字与过敏原。 */
  function comboLines(combo) {
    if (!combo) return []
    return combo.items
      .map((pick) => {
        const item = findItem(pick.item_id)
        return item ? { ...item, qty: pick.qty } : null
      })
      .filter(Boolean)
  }

  function categoryIcon(catId) {
    const cat = categories.value.find((row) => row.id === catId)
    return cat ? cat.icon : 'cake'
  }

  return {
    categories,
    items,
    combos,
    comboDiscount,
    loading,
    error,
    activeCat,
    currentItems,
    activeCategory,
    load,
    pickCategory,
    findItem,
    findCombo,
    comboLines,
    categoryIcon
  }
})
