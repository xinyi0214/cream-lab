<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import FoodArt from './FoodArt.vue'
import { cloneSpec, defaultSpec } from '../utils/spec'
import { formatMoney } from '../utils/money'
import { executeCart } from '../api/client'
import { isSoldOut, kcalFor, stockFor } from '../utils/nutrition'

const props = defineProps({
  item: { type: Object, default: null },
  icon: { type: String, default: 'cake' }
})

const emit = defineEmits(['close', 'confirm'])

const spec = ref({})
const qty = ref(1)
const preview = ref(null)

let timer = null
let seq = 0

/** 问服务端要价。前端不算钱，连单价都不乘数量。 */
async function refresh() {
  if (!props.item) return
  const mine = ++seq
  try {
    const data = await executeCart([], [
      { type: 'add_item', item_id: props.item.id, spec: spec.value, qty: qty.value }
    ])
    if (mine !== seq) return
    const line = data.cart[0]
    preview.value = line ? { unit: line.unit_price, total: line.line_total } : null
  } catch (err) {
    if (mine === seq) preview.value = null
  }
}

watch(
  [spec, qty],
  () => {
    clearTimeout(timer)
    timer = setTimeout(refresh, 120)
  },
  { deep: true }
)

watch(
  () => props.item,
  (item) => {
    if (!item) return
    spec.value = defaultSpec(item)
    qty.value = 1
    preview.value = null
  },
  { immediate: true }
)

onBeforeUnmount(() => clearTimeout(timer))

const unitText = computed(() => (preview.value ? formatMoney(preview.value.unit) : '—'))
const totalText = computed(() => (preview.value ? formatMoney(preview.value.total) : '—'))
const groups = computed(() => props.item?.specs || [])

/** 随当前选中规格实时算的热量和库存。 */
const kcalText = computed(() => {
  if (!props.item) return ''
  const value = kcalFor(props.item, spec.value)
  return value ? `约 ${value} kcal` : ''
})
const remaining = computed(() => (props.item ? stockFor(props.item, spec.value) : 0))
const soldOut = computed(() => isSoldOut(props.item, spec.value))

function isPicked(group, option) {
  return (spec.value[group.key] || []).includes(option.label)
}

function pick(group, option) {
  const picked = spec.value[group.key] || []
  if (group.type === 'single') {
    spec.value[group.key] = [option.label]
    return
  }
  if (picked.includes(option.label)) {
    spec.value[group.key] = picked.filter((label) => label !== option.label)
    return
  }
  if (group.max && picked.length >= group.max) {
    return
  }
  spec.value[group.key] = [...picked, option.label]
}

function multiHint(group) {
  return group.max ? `选 ${group.max} 种` : '可多选'
}

function submit() {
  if (!props.item || qty.value < 1 || soldOut.value) return
  emit('confirm', { item: props.item, spec: cloneSpec(spec.value), qty: qty.value })
}
</script>

<template>
  <div v-if="item" class="mask" @click.self="emit('close')">
    <section class="sheet" role="dialog" aria-modal="true" :aria-label="item.name">
      <button class="close" type="button" aria-label="关闭" @click="emit('close')">×</button>

      <header class="head">
        <div class="art"><FoodArt :name="icon" /></div>
        <div class="meta">
          <h3>{{ item.name }}</h3>
          <p>{{ item.desc }}</p>
        </div>
      </header>

      <section class="recipe">
        <div class="recipe-row">
          <span class="recipe-label">过敏原</span>
          <span class="recipe-value" :class="{ none: !item.allergens?.length }">
            {{ item.allergens?.length ? item.allergens.join('、') : '未标注，到店请再确认一次' }}
          </span>
        </div>
        <div v-if="item.ingredients" class="recipe-row">
          <span class="recipe-label">原料</span>
          <span class="recipe-value">{{ item.ingredients }}</span>
        </div>
      </section>

      <div class="nutrition">
        <span v-if="kcalText" class="kcal">{{ kcalText }}</span>
        <span class="stock" :class="{ none: soldOut }">
          {{ soldOut ? '当前规格已售罄' : `剩 ${remaining} 份` }}
        </span>
      </div>

      <div v-for="group in groups" :key="group.key" class="group">
        <div class="group-head">
          <span class="label">{{ group.label }}</span>
          <span v-if="group.type === 'multi'" class="hint">{{ multiHint(group) }}</span>
        </div>
        <div class="chips">
          <button
            v-for="option in group.options"
            :key="option.label"
            type="button"
            class="chip"
            :class="{ on: isPicked(group, option) }"
            @click="pick(group, option)"
          >
            {{ option.label }}<em v-if="option.delta">+{{ option.delta }}</em>
          </button>
        </div>
      </div>

      <footer class="foot">
        <div class="qty">
          <button type="button" :disabled="qty <= 1" aria-label="减少" @click="qty -= 1">−</button>
          <span>{{ qty }}</span>
          <button type="button" aria-label="增加" @click="qty += 1">+</button>
        </div>
        <button class="submit" type="button" :disabled="soldOut" @click="submit">
          {{ soldOut ? '已售罄' : `加入购物车 · ${totalText}` }}
          <em v-if="!soldOut">单价 {{ unitText }}，由后端计算</em>
          <em v-else>换个规格试试</em>
        </button>
      </footer>
    </section>
  </div>
</template>

<style scoped>
.mask {
  position: fixed;
  inset: 0;
  background: rgba(58, 46, 40, 0.28);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  z-index: 40;
}

.sheet {
  position: relative;
  width: 100%;
  max-width: 420px;
  max-height: 86vh;
  overflow-y: auto;
  background: var(--card);
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: 28px 18px 28px 18px;
  padding: 22px 22px 18px;
}

.close {
  position: absolute;
  top: 12px;
  right: 14px;
  font-size: 20px;
  line-height: 1;
  color: var(--ink-3);
}

.head {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  padding-right: 20px;
}

.art {
  flex: 0 0 62px;
  height: 62px;
  display: grid;
  place-items: center;
}

.art :deep(svg) {
  width: 58px;
  height: 58px;
}

.meta h3 {
  font-family: var(--font-serif);
  font-size: 18px;
  color: var(--ink);
}

.meta p {
  margin-top: 5px;
  font-size: 11.5px;
  line-height: 1.7;
  color: var(--ink-2);
}

.recipe {
  margin-top: 14px;
  padding: 10px 12px;
  background: var(--paper);
  border-radius: 14px 10px 14px 10px;
}

.recipe-row {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  font-size: 11px;
  line-height: 1.7;
}

.recipe-row + .recipe-row {
  margin-top: 6px;
}

.recipe-label {
  flex: 0 0 auto;
  color: var(--ink-3);
  letter-spacing: 0.08em;
}

.recipe-value {
  color: var(--ink-2);
}

.recipe-value.none {
  color: var(--red);
}

.group {
  margin-top: 16px;
}

.nutrition {
  display: flex;
  align-items: baseline;
  gap: 10px;
  margin-top: 16px;
  font-size: 11.5px;
}

.nutrition .kcal {
  color: var(--ink-2);
}

.nutrition .stock {
  color: var(--ink-3);
}

.nutrition .stock.none {
  color: var(--red);
}

.group-head {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin-bottom: 8px;
}

.label {
  font-size: 12.5px;
  color: var(--ink);
  letter-spacing: 0.06em;
}

.hint {
  font-size: 10.5px;
  color: var(--ink-3);
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.chip {
  font-size: 12px;
  color: var(--ink-2);
  background: var(--paper);
  border: 1px solid transparent;
  border-radius: 14px;
  padding: 6px 12px;
  transition: all 0.14s ease;
}

.chip em {
  font-style: normal;
  font-size: 10.5px;
  color: var(--ink-3);
  margin-left: 3px;
}

.chip.on {
  color: var(--red);
  background: var(--card);
  border-color: var(--red);
}

.chip.on em {
  color: var(--red);
}

.foot {
  margin-top: 20px;
  padding-top: 14px;
  border-top: 1px dashed var(--line);
  display: flex;
  align-items: center;
  gap: 12px;
}

.qty {
  display: flex;
  align-items: center;
  gap: 10px;
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: 16px;
  padding: 4px 10px;
  font-size: 13px;
  color: var(--ink);
}

.qty button {
  width: 18px;
  font-size: 15px;
  color: var(--red);
}

.qty button:disabled {
  color: var(--ink-3);
}

.submit {
  flex: 1;
  background: var(--red);
  color: var(--card);
  border-radius: 16px;
  padding: 10px 12px;
  font-size: 13.5px;
  letter-spacing: 0.04em;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.submit em {
  font-style: normal;
  font-size: 10.5px;
  opacity: 0.78;
}

.submit:hover {
  background: var(--red-ink);
}

.submit:disabled {
  background: var(--line);
  cursor: not-allowed;
}
</style>
