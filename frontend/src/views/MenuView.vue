<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useMenuStore } from '../stores/menu'
import { useCartStore } from '../stores/cart'
import { useAdminStore } from '../stores/admin'
import ProductCard from '../components/ProductCard.vue'
import ComboCard from '../components/ComboCard.vue'
import SpecSheet from '../components/SpecSheet.vue'
import DetailSheet from '../components/DetailSheet.vue'

const menu = useMenuStore()
const cart = useCartStore()
const admin = useAdminStore()

const picking = ref(null)
const viewing = ref(null)
const asking = ref(false)
const tokenInput = ref('')
const fileInput = ref(null)
const swapTarget = ref(null)
let noticeTimer = null

watch(
  () => [cart.notice, admin.notice, admin.error],
  () => {
    clearTimeout(noticeTimer)
    noticeTimer = setTimeout(() => {
      cart.clearNotice()
      admin.clearNotice()
    }, 2800)
  }
)

onBeforeUnmount(() => clearTimeout(noticeTimer))

const sheetIcon = computed(() => (picking.value ? menu.categoryIcon(picking.value.cat) : 'cake'))
const showEmpty = computed(() => !menu.loading && !menu.error && menu.currentItems.length === 0)
const banner = computed(() => admin.error || admin.notice || cart.notice)

onMounted(() => {
  if (!menu.items.length) {
    menu.load()
  }
  admin.resume()
})

function openSheet(item) {
  viewing.value = null
  picking.value = item
}

/** 点图或标题看详情，规格弹层此时不能同时开着。 */
function openDetail(item) {
  picking.value = null
  viewing.value = item
}

/** 详情里点推荐卡的加号，直接加购，不弹规格。 */
async function addFromDetail({ item, spec, qty }) {
  await cart.add(item, spec, qty)
}

/** 详情里点选规格加购，关掉详情再开规格弹层。 */
function pickFromDetail(item) {
  viewing.value = null
  picking.value = item
}

async function confirmAdd({ item, spec, qty }) {
  picking.value = null
  await cart.add(item, spec, qty)
}

async function addCombo(combo) {
  await cart.addCombo(combo.id)
}

async function submitToken() {
  if (await admin.enter(tokenInput.value)) {
    asking.value = false
    tokenInput.value = ''
  }
}

function cancelAsk() {
  asking.value = false
  tokenInput.value = ''
  admin.clearNotice()
}

function askSwap(item) {
  swapTarget.value = item
  fileInput.value?.click()
}

async function onFile(event) {
  const file = event.target.files?.[0]
  // 清掉值，不然同一张图连选两次不会触发 change
  event.target.value = ''
  if (!file || !swapTarget.value) return
  await admin.swap(swapTarget.value.id, file)
  swapTarget.value = null
}
</script>

<template>
  <section class="menu">
    <div class="admin">
      <template v-if="!admin.active">
        <button v-if="!asking" type="button" class="admin-btn" @click="asking = true">管理</button>
        <form v-else class="admin-form" @submit.prevent="submitToken">
          <input
            v-model="tokenInput"
            type="password"
            class="admin-input"
            placeholder="管理员口令"
            autocomplete="off"
          />
          <button type="submit" class="admin-btn solid" :disabled="admin.busy">
            {{ admin.busy ? '验证中' : '确定' }}
          </button>
          <button type="button" class="admin-btn" @click="cancelAsk">取消</button>
        </form>
      </template>
      <template v-else>
        <span class="admin-on">管理模式 · 点商品图上的按钮换图</span>
        <button type="button" class="admin-btn" @click="admin.exit()">退出</button>
      </template>
    </div>

    <input ref="fileInput" type="file" accept="image/jpeg,image/png,image/webp" hidden @change="onFile" />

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
        :manage="admin.active"
        @add="openSheet"
        @detail="openDetail"
        @swap="askSwap"
      />
    </div>

    <section v-if="menu.combos.length" class="combos">
      <div class="combo-head">
        <h2>套餐</h2>
        <span>整份比单点便宜，点一下自动展开成几样</span>
      </div>
      <div class="combo-grid">
        <ComboCard
          v-for="combo in menu.combos"
          :key="combo.id"
          :combo="combo"
          :lines="menu.comboLines(combo)"
          @add="addCombo"
        />
      </div>
    </section>

    <DetailSheet
      :item="viewing"
      :icon="viewing ? menu.categoryIcon(viewing.cat) : 'cake'"
      @close="viewing = null"
      @add="addFromDetail"
      @pick="pickFromDetail"
    />

    <SpecSheet
      :item="picking"
      :icon="sheetIcon"
      @close="picking = null"
      @confirm="confirmAdd"
    />

    <transition name="toast">
      <p v-if="banner" class="toast">{{ banner }}</p>
    </transition>
  </section>
</template>

<style scoped>
.menu {
  padding-bottom: 120px;
}

.admin {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  min-height: 30px;
  padding-bottom: 6px;
}

.admin-form {
  display: flex;
  align-items: center;
  gap: 8px;
}

.admin-input {
  width: 150px;
  font-size: 12px;
  color: var(--ink);
  background: var(--card);
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: 10px;
  padding: 5px 10px;
  letter-spacing: 0.06em;
}

.admin-input:focus {
  outline: none;
  border-color: rgba(163, 43, 43, 0.45);
}

.admin-btn {
  font-size: 11.5px;
  color: var(--ink-3);
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: 10px;
  padding: 4px 11px;
  letter-spacing: 0.04em;
  transition: all 0.16s ease;
}

.admin-btn:hover {
  color: var(--red);
  border-color: rgba(163, 43, 43, 0.4);
}

.admin-btn.solid {
  color: var(--card);
  background: var(--red);
  border-color: var(--red);
}

.admin-btn.solid:disabled {
  background: var(--line);
  border-color: var(--line);
  cursor: not-allowed;
}

.admin-on {
  font-size: 11px;
  color: var(--red);
  letter-spacing: 0.04em;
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

.combos {
  margin-top: 32px;
  padding-top: 22px;
  border-top: var(--stroke-thin) dashed var(--line);
}

.combo-head {
  display: flex;
  align-items: baseline;
  gap: 10px;
  margin-bottom: 14px;
}

.combo-head h2 {
  font-family: var(--font-serif);
  font-size: 17px;
  color: var(--ink);
  letter-spacing: 0.06em;
}

.combo-head span {
  font-size: 11px;
  color: var(--ink-3);
}

.combo-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
  gap: 14px;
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
