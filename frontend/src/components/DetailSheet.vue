<script setup>
/** 商品详情弹层。看大图与全套说明，下半部分调只读配餐接口出推荐搭配。 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import FoodArt from './FoodArt.vue'
import { fetchPlan, fetchReviews } from '../api/client'
import { defaultSpec } from '../utils/spec'
import { formatMoney } from '../utils/money'
import { kcalFor, stockFor } from '../utils/nutrition'
import { galleryShots, reviewDate } from '../utils/review'
import { useMenuStore } from '../stores/menu'

const props = defineProps({
  item: { type: Object, default: null },
  icon: { type: String, default: 'cake' }
})

const emit = defineEmits(['close', 'add', 'pick'])

const menu = useMenuStore()
const people = ref(2)
const plan = ref(null)
const loading = ref(false)
const error = ref('')
let seq = 0

/** 画廊图片。多图商品用 images，单图老数据退回 image，都没有就画线稿。 */
const shots = computed(() => galleryShots(props.item))

const current = ref(0)
const lightboxUrl = ref('')

/** 横滑到哪张就点亮哪个点。 */
function onScroll(event) {
  const el = event.target
  if (!el.clientWidth) return
  current.value = Math.round(el.scrollLeft / el.clientWidth)
}

function openLightbox(url) {
  lightboxUrl.value = url
}

/** 评价区。条数与平均分由接口一起给，详情里不用自己算。 */
const reviews = ref([])
const reviewCount = ref(0)
const reviewAvg = ref(0)

async function loadReviews(itemId) {
  reviews.value = []
  reviewCount.value = 0
  reviewAvg.value = 0
  try {
    const data = await fetchReviews(itemId)
    reviews.value = data.rows || []
    reviewCount.value = data.count || 0
    reviewAvg.value = data.avg || 0
  } catch {
    // 评价没取到不影响看商品，静默降级，不弹错误
  }
}

function formatDate(value) {
  return reviewDate(value)
}

/** 详情里展示的默认规格热量与库存，没点进规格弹层前先用默认规格算。 */
const baseKcal = computed(() => kcalFor(props.item, defaultSpec(props.item)))
const defaultStock = computed(() => stockFor(props.item, defaultSpec(props.item)))

/** 推荐里把当前这道去掉，免得弹层里推荐自己。再取前三道，卡片不要太长。 */
const picks = computed(() => {
  const lines = (plan.value?.lines || []).filter((line) => line.item_id !== props.item?.id)
  return lines.slice(0, 3).map((line) => ({
    ...line,
    item: menu.findItem(line.item_id)
  }))
})

async function load() {
  if (!props.item) return
  const mine = ++seq
  loading.value = true
  error.value = ''
  try {
    const data = await fetchPlan(people.value)
    if (mine === seq) plan.value = data
  } catch (err) {
    if (mine === seq) {
      plan.value = null
      error.value = err.message || '推荐没能取回来'
    }
  } finally {
    if (mine === seq) loading.value = false
  }
}

watch(
  () => props.item?.id,
  () => {
    plan.value = null
    people.value = 2
    current.value = 0
    lightboxUrl.value = ''
    load()
    if (props.item?.id) loadReviews(props.item.id)
  },
  { immediate: true }
)

function setPeople(value) {
  if (people.value === value) return
  people.value = value
  load()
}

/** 推荐卡上的加号直接加购，规格用默认的那套。要改规格走下面的加购按钮。 */
function addPick(line) {
  if (!line.item) return
  emit('add', { item: line.item, spec: defaultSpec(line.item), qty: line.qty || 1 })
}

function addThis() {
  emit('pick', props.item)
}

onBeforeUnmount(() => {
  seq += 1
})
</script>

<template>
  <div v-if="item" class="mask" @click.self="emit('close')">
    <section class="sheet" role="dialog" aria-modal="true" :aria-label="`${item.name} 详情`">
      <button class="close" type="button" aria-label="关闭详情" @click="emit('close')">×</button>

      <div class="hero">
        <div v-if="shots.length" class="gallery" @scroll="onScroll">
          <button
            v-for="(url, index) in shots"
            :key="url"
            type="button"
            class="slide"
            :aria-label="`看第 ${index + 1} 张大图`"
            @click="openLightbox(url)"
          >
            <img :src="url" :alt="`${item.name} 第 ${index + 1} 张`" loading="lazy" />
          </button>
        </div>
        <div v-else class="art"><FoodArt :name="icon" /></div>
        <span v-if="shots.length > 1" class="dots">
          <i v-for="(url, index) in shots" :key="url" :class="{ on: index === current }" />
        </span>
        <span v-if="shots.length > 1" class="shot-count">{{ current + 1 }}/{{ shots.length }}</span>
      </div>

      <header class="head">
        <div class="title">
          <h2>{{ item.name }}</h2>
          <p v-if="item.name_en" class="name-en">{{ item.name_en }}</p>
        </div>
        <span class="price">{{ formatMoney(item.price) }}<em>/{{ item.unit }}</em></span>
      </header>

      <div class="tags">
        <span v-for="tag in item.tags" :key="tag" class="tag">{{ tag }}</span>
      </div>

      <p class="desc">{{ item.desc }}</p>

      <section class="recipe">
        <div v-if="baseKcal" class="row">
          <span class="label">热量</span>
          <span class="value">约 {{ baseKcal }} kcal / 份</span>
        </div>
        <div class="row">
          <span class="label">过敏原</span>
          <span class="value" :class="{ none: !item.allergens?.length }">
            {{ item.allergens?.length ? item.allergens.join('、') : '未标注，到店请再确认一次' }}
          </span>
        </div>
        <div v-if="item.ingredients" class="row">
          <span class="label">原料</span>
          <span class="value">{{ item.ingredients }}</span>
        </div>
      </section>

      <button class="add-main" type="button" :disabled="defaultStock <= 0" @click="addThis">
        {{ defaultStock <= 0 ? '已售罄' : '选规格加购' }}
      </button>

      <section v-if="reviewCount" class="reviews">
        <div class="review-head">
          <h3>大家怎么说</h3>
          <span class="review-score">{{ reviewAvg.toFixed(1) }}/5 · {{ reviewCount }} 条</span>
        </div>
        <ul class="review-list">
          <li v-for="row in reviews" :key="row.id" class="review">
            <div class="r-top">
              <span class="r-stars" :aria-label="`${row.rating} 星`">
                <i v-for="n in 5" :key="n" :class="{ on: row.rating >= n }">★</i>
              </span>
              <time class="r-date">{{ formatDate(row.created_at) }}</time>
            </div>
            <p v-if="row.content" class="r-text">{{ row.content }}</p>
            <div v-if="row.images?.length" class="r-shots">
              <img
                v-for="url in row.images"
                :key="url"
                :src="url"
                :alt="`${item.name} 的评价图`"
                loading="lazy"
                @click="openLightbox(url)"
              />
            </div>
            <p v-if="row.reply" class="r-reply">店家回复：{{ row.reply }}</p>
          </li>
        </ul>
      </section>
      <p v-else class="review-empty">还没有人评过，买过的顾客可以说两句</p>

      <section class="pair">
        <div class="pair-head">
          <h3>推荐搭配</h3>
          <div class="people">
            <button
              v-for="n in [1, 2, 3, 4]"
              :key="n"
              type="button"
              :class="{ on: people === n }"
              @click="setPeople(n)"
            >{{ n }} 人</button>
          </div>
        </div>

        <p v-if="loading" class="hint">正在配一桌…</p>
        <p v-else-if="error" class="hint err">{{ error }}</p>
        <p v-else-if="!picks.length" class="hint">这一桌暂时没配出来，换个说法问助手也行。</p>

        <div v-else class="picks">
          <article v-for="line in picks" :key="line.item_id" class="pick">
            <div class="pick-art">
              <img v-if="line.item?.image" :src="line.item.image" :alt="line.name" />
              <FoodArt v-else :name="line.item ? menu.categoryIcon(line.item.cat) : 'cake'" />
            </div>
            <span class="pick-name">{{ line.name }}</span>
            <span class="pick-qty">×{{ line.qty }} · {{ formatMoney(line.line_total) }}</span>
            <button type="button" :disabled="!line.item" @click="addPick(line)">加</button>
          </article>
        </div>

        <p v-if="plan?.reason && !loading" class="reason">{{ plan.reason }}</p>
      </section>
    </section>

    <div v-if="lightboxUrl" class="lightbox" @click.self="lightboxUrl = ''">
      <img :src="lightboxUrl" :alt="`${item.name} 大图`" />
      <button type="button" class="lightbox-x" aria-label="关闭大图" @click="lightboxUrl = ''">×</button>
    </div>
  </div>
</template>

<style scoped>
.mask {
  position: fixed;
  inset: 0;
  background: rgba(58, 46, 40, 0.34);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 18px;
  z-index: 45;
}

.sheet {
  position: relative;
  width: 100%;
  max-width: 460px;
  max-height: 90vh;
  overflow-y: auto;
  background: var(--card);
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: 28px 18px 28px 18px;
  padding: 16px 20px 20px;
}

.close {
  position: absolute;
  top: 10px;
  right: 14px;
  z-index: 2;
  width: 30px;
  height: 30px;
  border-radius: 50%;
  border: 1px solid var(--line-soft);
  background: rgba(255, 253, 250, 0.94);
  color: var(--ink-2);
  font-size: 19px;
  line-height: 1;
}

.hero {
  position: relative;
  height: 250px;
  border-radius: 20px 14px 20px 14px;
  overflow: hidden;
  background: var(--paper-deep);
  display: grid;
  place-items: center;
}

.gallery {
  display: flex;
  width: 100%;
  height: 100%;
  overflow-x: auto;
  scroll-snap-type: x mandatory;
  scrollbar-width: none;
}

.gallery::-webkit-scrollbar {
  display: none;
}

.slide {
  flex: 0 0 100%;
  height: 100%;
  scroll-snap-align: center;
  padding: 0;
  border: none;
  background: var(--paper-deep);
  cursor: zoom-in;
}

.slide img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.dots {
  position: absolute;
  bottom: 10px;
  left: 50%;
  transform: translateX(-50%);
  display: flex;
  gap: 4px;
  pointer-events: none;
}

.dots i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.7);
  box-shadow: 0 0 0 1px rgba(58, 46, 40, 0.14);
}

.dots i.on {
  background: var(--red);
}

.shot-count {
  position: absolute;
  /* 右上角是关闭按钮，角标要让开它，否则两样叠在一起 */
  top: 14px;
  right: 52px;
  z-index: 2;
  font-size: 10.5px;
  color: var(--card);
  background: rgba(58, 46, 40, 0.5);
  border-radius: 999px;
  padding: 1px 8px;
  letter-spacing: 0.04em;
}

.hero .art :deep(svg) {
  width: 130px;
  height: 130px;
}

.head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  margin-top: 14px;
}

.title h2 {
  font-family: var(--font-serif);
  font-size: 23px;
  color: var(--ink);
}

.name-en {
  font-size: 11px;
  font-style: italic;
  letter-spacing: 0.08em;
  color: var(--ink-3);
  margin-top: 2px;
}

.price {
  font-family: var(--font-serif);
  font-size: 20px;
  color: var(--red);
  white-space: nowrap;
}

.price em {
  font-style: normal;
  font-size: 11px;
  color: var(--ink-3);
}

.tags {
  display: flex;
  gap: 6px;
  margin-top: 10px;
  flex-wrap: wrap;
}

.tag {
  font-size: 10.5px;
  color: var(--red);
  border: 1px solid var(--line-soft);
  border-radius: 8px;
  padding: 1px 7px;
}

.desc {
  margin-top: 12px;
  font-size: 12.5px;
  line-height: 1.85;
  color: var(--ink-2);
}

.recipe {
  margin-top: 12px;
  padding: 10px 0;
  border-top: var(--stroke-thin) dashed var(--line);
  border-bottom: var(--stroke-thin) dashed var(--line);
}

.row {
  display: flex;
  gap: 10px;
  padding: 3px 0;
  font-size: 11.5px;
  line-height: 1.7;
}

.label {
  flex: 0 0 44px;
  color: var(--red);
}

.value {
  color: var(--ink-2);
}

.value.none {
  color: var(--ink-3);
}

.add-main {
  width: 100%;
  margin-top: 14px;
  padding: 10px;
  border: none;
  border-radius: var(--radius-md);
  background: var(--red);
  color: var(--card);
  font-size: 13px;
  letter-spacing: 0.06em;
}

.add-main:disabled {
  background: var(--line);
  cursor: not-allowed;
}

.pair {
  margin-top: 18px;
}

.pair-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.pair-head h3 {
  font-family: var(--font-serif);
  font-size: 15px;
  color: var(--ink);
}

.people {
  display: flex;
  gap: 4px;
}

.people button {
  font-size: 10.5px;
  padding: 3px 8px;
  border-radius: 8px;
  border: 1px solid var(--line-soft);
  background: transparent;
  color: var(--ink-2);
}

.people button.on {
  background: var(--red-soft);
  border-color: var(--red);
  color: var(--red);
}

.hint {
  margin-top: 12px;
  font-size: 11.5px;
  color: var(--ink-3);
}

.hint.err {
  color: var(--red);
}

.picks {
  margin-top: 10px;
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
}

.pick {
  position: relative;
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: 12px;
  padding: 6px;
  background: var(--card);
  text-align: left;
}

.pick-art {
  height: 74px;
  border-radius: 8px;
  overflow: hidden;
  background: var(--paper-deep);
  display: grid;
  place-items: center;
}

.pick-art img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.pick-art :deep(svg) {
  width: 54px;
  height: 54px;
}

.pick-name {
  display: block;
  margin-top: 5px;
  font-size: 11px;
  color: var(--ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.pick-qty {
  display: block;
  font-size: 10px;
  color: var(--ink-3);
}

.pick button {
  margin-top: 5px;
  padding: 2px 10px;
  border-radius: 8px;
  border: 1px solid var(--red);
  background: transparent;
  color: var(--red);
  font-size: 10.5px;
}

.pick button:disabled {
  opacity: 0.4;
}

.reason {
  margin-top: 10px;
  font-size: 11px;
  line-height: 1.7;
  color: var(--ink-3);
}

.reviews {
  margin-top: 18px;
}

.review-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
}

.review-head h3 {
  font-family: var(--font-serif);
  font-size: 15px;
  color: var(--ink);
}

.review-score {
  font-size: 11px;
  color: var(--ink-3);
}

.review-list {
  list-style: none;
  margin-top: 10px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.review {
  border-top: var(--stroke-thin) dashed var(--line);
  padding-top: 9px;
}

.review:first-child {
  border-top: none;
  padding-top: 0;
}

.r-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.r-stars {
  display: flex;
  gap: 1px;
  font-size: 12px;
  color: var(--line);
}

.r-stars i {
  font-style: normal;
}

.r-stars i.on {
  color: var(--red);
}

.r-date {
  font-size: 10.5px;
  color: var(--ink-3);
  letter-spacing: 0.02em;
}

.r-text {
  margin-top: 4px;
  font-size: 12px;
  line-height: 1.75;
  color: var(--ink-2);
}

.r-shots {
  display: flex;
  gap: 6px;
  margin-top: 6px;
  flex-wrap: wrap;
}

.r-shots img {
  width: 66px;
  height: 66px;
  object-fit: cover;
  border-radius: 8px;
  border: var(--stroke-thin) solid var(--line-soft);
  cursor: zoom-in;
}

.r-reply {
  margin-top: 6px;
  font-size: 11.5px;
  line-height: 1.7;
  color: var(--ink-2);
  background: rgba(163, 43, 43, 0.05);
  border-left: 2px solid var(--red);
  border-radius: 0 6px 6px 0;
  padding: 5px 8px;
}

.review-empty {
  margin-top: 16px;
  font-size: 11.5px;
  color: var(--ink-3);
  border-top: var(--stroke-thin) dashed var(--line);
  padding-top: 10px;
}

.lightbox {
  position: fixed;
  inset: 0;
  z-index: 60;
  background: rgba(30, 24, 20, 0.86);
  display: grid;
  place-items: center;
  padding: 20px;
}

.lightbox img {
  max-width: 100%;
  max-height: 88vh;
  border-radius: 12px;
  object-fit: contain;
}

.lightbox-x {
  position: absolute;
  top: 16px;
  right: 18px;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: rgba(255, 253, 250, 0.16);
  color: #fff;
  font-size: 22px;
  line-height: 1;
  display: grid;
  place-items: center;
}

@media (max-width: 560px) {
  .hero { height: 200px; }
  .sheet { padding: 14px 16px 18px; }
}
</style>
