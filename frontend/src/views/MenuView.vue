<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useMenuStore } from '../stores/menu'
import { useCartStore } from '../stores/cart'
import ProductCard from '../components/ProductCard.vue'
import SpecSheet from '../components/SpecSheet.vue'

const menu = useMenuStore()
const cart = useCartStore()

const picking = ref(null)
let noticeTimer = null

watch(
  () => cart.notice,
  (message) => {
    if (!message) return
    clearTimeout(noticeTimer)
    noticeTimer = setTimeout(() => cart.clearNotice(), 2600)
  }
)

onBeforeUnmount(() => clearTimeout(noticeTimer))

const sheetIcon = computed(() => (picking.value ? menu.categoryIcon(picking.value.cat) : 'cake'))
const showEmpty = computed(() => !menu.loading && !menu.error && menu.currentItems.length === 0)

onMounted(() => {
  if (!menu.items.length) {
    menu.load()
  }
})

function openSheet(item) {
  picking.value = item
}

async function confirmAdd({ item, spec, qty }) {
  picking.value = null
  await cart.add(item, spec, qty)
}
</script>

<template>
  <section class="menu">
    <nav class="tabs">
      <button
        v-for="cat in menu.categories"
        :key="cat.id"
        type="button"
        class="tab"
        :class="{ on: cat.id === menu.activeCat }"
        @click="menu.pickCategory(cat.id)"
      >
        {{ cat.name }}
      </button>
    </nav>

    <p v-if="menu.activeCategory" class="intro">{{ menu.activeCategory.intro }}</p>

    <div v-if="menu.loading" class="grid">
      <div v-for="n in 6" :key="n" class="skeleton" />
    </div>

    <div v-else-if="menu.error" class="notice">
      <p class="notice-title">菜单没能取回来</p>
      <p class="notice-body">{{ menu.error }}。确认后端已启动：在 backend 目录执行 uvicorn app.main:app --reload --port 8000</p>
      <button type="button" class="retry" @click="menu.load()">重试</button>
    </div>

    <div v-else-if="showEmpty" class="notice">
      <p class="notice-title">这个分类今天没上架</p>
      <p class="notice-body">换一个分类看看，或者问助手有没有别的。</p>
    </div>

    <div v-else class="grid">
      <ProductCard
        v-for="item in menu.currentItems"
        :key="item.id"
        :item="item"
        :icon="menu.categoryIcon(item.cat)"
        @add="openSheet"
      />
    </div>

    <SpecSheet
      :item="picking"
      :icon="sheetIcon"
      @close="picking = null"
      @confirm="confirmAdd"
    />

    <transition name="toast">
      <p v-if="cart.notice" class="toast">{{ cart.notice }}</p>
    </transition>
  </section>
</template>

<style scoped>
.menu {
  padding-bottom: 120px;
}

.tabs {
  display: flex;
  gap: 8px;
  overflow-x: auto;
  padding: 2px 0 12px;
  scrollbar-width: none;
}

.tabs::-webkit-scrollbar {
  display: none;
}

.tab {
  flex: 0 0 auto;
  font-size: 12.5px;
  color: var(--ink-2);
  background: var(--card);
  border: var(--stroke-thin) solid transparent;
  border-radius: 999px;
  padding: 7px 15px;
  letter-spacing: 0.05em;
  transition: all 0.16s ease;
}

.tab:hover {
  color: var(--red);
}

.tab.on {
  color: var(--card);
  background: var(--red);
  transform: rotate(-1.2deg);
}

.intro {
  font-size: 11.5px;
  color: var(--ink-3);
  padding: 0 2px 12px;
  letter-spacing: 0.04em;
}

.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(186px, 1fr));
  gap: 14px;
}

.skeleton {
  height: 268px;
  border-radius: 24px 16px 24px 16px;
  border: var(--stroke-thin) dashed var(--line);
  background: rgba(255, 253, 250, 0.5);
  animation: breathe 1.4s ease-in-out infinite;
}

@keyframes breathe {
  0%, 100% { opacity: 0.55; }
  50% { opacity: 1; }
}

.notice {
  border: var(--stroke-thin) dashed var(--line);
  border-radius: 24px 16px 24px 16px;
  padding: 28px 24px;
  background: rgba(255, 253, 250, 0.6);
  text-align: center;
}

.notice-title {
  font-family: var(--font-serif);
  font-size: 15px;
  color: var(--ink);
}

.notice-body {
  margin-top: 8px;
  font-size: 11.5px;
  line-height: 1.8;
  color: var(--ink-2);
}

.retry {
  margin-top: 14px;
  font-size: 12px;
  color: var(--red);
  border-bottom: 1px dashed var(--red);
  padding-bottom: 2px;
}

.toast {
  position: fixed;
  top: 22px;
  left: 50%;
  transform: translateX(-50%);
  background: var(--ink);
  color: var(--card);
  font-size: 12px;
  padding: 8px 16px;
  border-radius: 12px;
  z-index: 50;
  max-width: min(420px, calc(100% - 40px));
}

.toast-enter-active,
.toast-leave-active {
  transition: opacity 0.18s ease, transform 0.18s ease;
}

.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translate(-50%, -6px);
}
</style>
