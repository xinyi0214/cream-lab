<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useMenuStore } from '../stores/menu'
import { useCartStore } from '../stores/cart'
import { fetchPurchaseRanking, fetchRatingRanking } from '../api/client'
import ProductCard from '../components/ProductCard.vue'
import ComboCard from '../components/ComboCard.vue'
import SpecSheet from '../components/SpecSheet.vue'
import DetailSheet from '../components/DetailSheet.vue'

const menu = useMenuStore()
const cart = useCartStore()

const picking = ref(null)
const viewing = ref(null)
const ranking = ref([])
const rankingExpanded = ref(false)
const ratingRanking = ref([])
const ratingMinCount = ref(3)
let noticeTimer = null

watch(
  () => cart.notice,
  () => {
    clearTimeout(noticeTimer)
    noticeTimer = setTimeout(() => cart.clearNotice(), 2800)
  }
)

onBeforeUnmount(() => clearTimeout(noticeTimer))

const sheetIcon = computed(() => (picking.value ? menu.categoryIcon(picking.value.cat) : 'cake'))
const showEmpty = computed(() => !menu.loading && !menu.error && menu.currentItems.length === 0)
const banner = computed(() => cart.notice)
const rankingTop = computed(() => ranking.value.slice(0, 5))

onMounted(() => {
  if (!menu.items.length) {
    menu.load()
  }
  loadRanking()
  loadRatingRanking()
})

async function loadRanking() {
  try {
    const data = await fetchPurchaseRanking()
    ranking.value = data.rows || []
  } catch {
    ranking.value = []
  }
}

/** 好评榜。门槛条数由后端给，空榜时用来说明为什么不显示。 */
async function loadRatingRanking() {
  try {
    const data = await fetchRatingRanking()
    ratingRanking.value = data.rows || []
    ratingMinCount.value = data.min_count || 3
  } catch {
    ratingRanking.value = []
  }
}

/** 榜单点击跳对应商品，找到就开详情。 */
function openRanking(row) {
  const item = menu.findItem(row.item_id)
  if (item) openDetail(item)
}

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
</script>

<template>
  <section class="menu">
    <div class="search">
      <input
        v-model="menu.query"
        type="search"
        class="search-input"
        placeholder="搜名字或标签，比如 低糖、招牌"
        autocomplete="off"
      />
    </div>

    <section v-if="rankingTop.length" class="ranking">
      <div class="rank-head">
        <h2>大家都在买</h2>
        <button v-if="ranking.length > 5" type="button" class="rank-toggle" @click="rankingExpanded = !rankingExpanded">
          {{ rankingExpanded ? '收起' : '看全部' }}
        </button>
      </div>
      <div class="rank-list">
        <button
          v-for="(row, index) in (rankingExpanded ? ranking : rankingTop)"
          :key="row.item_id"
          type="button"
          class="rank-item"
          @click="openRanking(row)"
        >
          <span class="rank-no" :class="{ top: index < 3 }">{{ index + 1 }}</span>
          <img v-if="row.image" :src="row.image" :alt="row.name" class="rank-img" />
          <span class="rank-name">{{ row.name }}</span>
          <span class="rank-count">买了 {{ row.count }} 次</span>
        </button>
      </div>
    </section>

    <section v-if="ratingRanking.length" class="ranking">
      <div class="rank-head">
        <h2>好评榜</h2>
        <span class="rank-note">满 {{ ratingMinCount }} 条评价才上榜</span>
      </div>
      <div class="rank-list">
        <button
          v-for="(row, index) in ratingRanking"
          :key="row.item_id"
          type="button"
          class="rank-item"
          @click="openRanking(row)"
        >
          <span class="rank-no" :class="{ top: index < 3 }">{{ index + 1 }}</span>
          <img v-if="row.image" :src="row.image" :alt="row.name" class="rank-img" />
          <span class="rank-name">{{ row.name }}</span>
          <span class="rank-count">{{ row.avg }} 分 · {{ row.count }} 条</span>
        </button>
      </div>
    </section>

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
      <p class="notice-title">{{ menu.query ? '没搜到' : '这个分类今天没上架' }}</p>
      <p class="notice-body">{{ menu.query ? '换个词试试，或者清空搜索看全部。' : '换一个分类看看，或者问助手有没有别的。' }}</p>
    </div>

    <div v-else class="grid">
      <ProductCard
        v-for="item in menu.currentItems"
        :key="item.id"
        :item="item"
        :icon="menu.categoryIcon(item.cat)"
        @add="openSheet"
        @detail="openDetail"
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

.search {
  margin-bottom: 16px;
}

.search-input {
  width: 100%;
  font-size: 13px;
  color: var(--ink);
  background: var(--card);
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: 999px;
  padding: 9px 18px;
  letter-spacing: 0.04em;
}

.search-input::placeholder {
  color: var(--ink-3);
}

.search-input:focus {
  outline: none;
  border-color: var(--red);
}

.ranking {
  margin-bottom: 18px;
  padding: 14px 16px;
  background: var(--card);
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: 18px 14px 18px 14px;
}

.rank-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 12px;
}

.rank-head h2 {
  font-family: var(--font-serif);
  font-size: 15px;
  color: var(--ink);
  letter-spacing: 0.06em;
}

.rank-toggle {
  font-size: 11px;
  color: var(--red);
  border-bottom: 1px dashed var(--red);
  padding-bottom: 1px;
}

.rank-note {
  font-size: 10.5px;
  color: var(--ink-3);
  letter-spacing: 0.02em;
}

.rank-list {
  display: flex;
  gap: 10px;
  overflow-x: auto;
  scrollbar-width: none;
  flex-wrap: wrap;
}

.rank-list::-webkit-scrollbar {
  display: none;
}

.rank-item {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 5px 12px 5px 6px;
  border: var(--stroke-thin) solid transparent;
  border-radius: 999px;
  transition: border-color 0.16s ease;
}

.rank-item:hover {
  border-color: var(--red);
}

.rank-no {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  font-size: 11px;
  font-weight: 600;
  color: var(--ink-3);
  background: var(--paper);
}

.rank-no.top {
  color: var(--card);
  background: var(--red);
}

.rank-img {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  object-fit: cover;
  border: var(--stroke-thin) solid var(--line);
}

.rank-name {
  font-size: 12px;
  color: var(--ink);
  white-space: nowrap;
}

.rank-count {
  font-size: 10.5px;
  color: var(--ink-3);
  white-space: nowrap;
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
