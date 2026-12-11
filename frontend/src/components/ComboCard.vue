<script setup>
/*
 * 套餐卡。套餐在购物车里不存在，点一下由服务端展开成几行真实商品。
 * 卡片上的原价、套餐价、省多少都由后端算好，这里只显示。
 */
import { computed } from 'vue'
import { formatMoney } from '../utils/money'

const props = defineProps({
  combo: { type: Object, required: true },
  lines: { type: Array, default: () => [] }
})

defineEmits(['add'])

const contentText = computed(() =>
  props.lines.map((item) => `${item.name}×${item.qty}`).join('、')
)

const allergens = computed(() => {
  const all = new Set()
  props.lines.forEach((item) => (item.allergens || []).forEach((tag) => all.add(tag)))
  return [...all]
})

const listText = computed(() => formatMoney(props.combo.list_price))
const finalText = computed(() => formatMoney(props.combo.final_price))
const saveText = computed(() => formatMoney(props.combo.saving))
</script>

<template>
  <article class="combo">
    <div class="top">
      <h3>{{ combo.name }}</h3>
      <span class="save">省 {{ saveText }}</span>
    </div>

    <p class="desc">{{ combo.desc }}</p>
    <p class="contents">{{ contentText }}</p>
    <p class="allergens" :class="{ none: !allergens.length }">
      {{ allergens.length ? `含 ${allergens.join('、')}` : '未标注过敏原' }}
    </p>

    <div class="foot">
      <span class="price">
        {{ finalText }}<em>原价 {{ listText }}</em>
      </span>
      <button class="add" type="button" :aria-label="`添加套餐 ${combo.name}`" @click="$emit('add', combo)">
        加入
      </button>
    </div>
  </article>
</template>

<style scoped>
.combo {
  display: flex;
  flex-direction: column;
  background: var(--card);
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: 24px 16px 24px 16px;
  padding: 16px;
  transition: transform 0.16s ease, border-color 0.16s ease;
}

.combo:hover {
  transform: translateY(-2px);
  border-color: rgba(163, 43, 43, 0.4);
}

.top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

h3 {
  font-family: var(--font-serif);
  font-size: 16px;
  color: var(--ink);
  letter-spacing: 0.04em;
}

.save {
  flex: 0 0 auto;
  font-size: 10.5px;
  color: var(--card);
  background: var(--red);
  border-radius: 8px;
  padding: 2px 7px;
  letter-spacing: 0.04em;
}

.desc {
  margin-top: 6px;
  font-size: 11.5px;
  line-height: 1.75;
  color: var(--ink-2);
}

.contents {
  margin-top: 8px;
  font-size: 11px;
  line-height: 1.8;
  color: var(--ink-2);
  padding: 6px 9px;
  background: var(--paper);
  border-radius: 10px 8px 10px 8px;
}

.allergens {
  margin-top: 8px;
  font-size: 10.5px;
  line-height: 1.6;
  color: var(--ink-3);
}

.allergens.none {
  color: rgba(120, 108, 96, 0.6);
}

.foot {
  margin-top: auto;
  padding-top: 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.price {
  font-family: var(--font-serif);
  font-size: 17px;
  color: var(--red);
  display: flex;
  align-items: baseline;
  gap: 6px;
}

.price em {
  font-style: normal;
  font-size: 10.5px;
  color: var(--ink-3);
  text-decoration: line-through;
}

.add {
  font-size: 12px;
  color: var(--card);
  background: var(--red);
  border-radius: 12px;
  padding: 6px 16px;
  letter-spacing: 0.06em;
  transition: background 0.16s ease;
}

.add:hover {
  background: var(--red-ink);
}
</style>
