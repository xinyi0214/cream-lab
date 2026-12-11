<script setup>
import { computed } from 'vue'
import { formatMoney } from '../utils/money'

const props = defineProps({
  plan: { type: Object, required: true },
  // 气泡里已经说过的话。说过就不再复述，卡片负责清单，气泡负责解释。
  spoken: { type: String, default: '' }
})

/** 预算用了多少。没设预算就不画条，画一条假的反而误导。 */
const pct = computed(() => {
  const budget = props.plan.budget
  if (!budget) return null
  return Math.max(6, Math.min(100, Math.round((props.plan.total / budget) * 100)))
})

const fromModel = computed(() => props.plan.source === 'model')

const showReason = computed(() => {
  const reason = (props.plan.reason || '').trim()
  if (!reason) return false
  return !(props.spoken || '').includes(reason)
})
</script>

<template>
  <article class="plan">
    <header class="head">
      <span class="tag">配餐</span>
      <span class="people">{{ plan.people }} 人</span>
      <span v-if="fromModel" class="from">照你说的配</span>
    </header>

    <ul class="lines">
      <li v-for="line in plan.lines" :key="line.item_id">
        <span class="name">{{ line.name }}</span>
        <span class="qty">×{{ line.qty }}</span>
        <span class="price">{{ formatMoney(line.line_total) }}</span>
      </li>
    </ul>

    <div class="nums">
      <span class="total">合计 {{ formatMoney(plan.total) }}</span>
      <span v-if="plan.remaining !== null && plan.remaining !== undefined" class="rest">
        剩 {{ formatMoney(plan.remaining) }}
      </span>
      <span v-else class="rest muted">没设预算</span>
    </div>

    <div v-if="pct !== null" class="bar" :title="`预算用了 ${pct}%`">
      <span class="fill" :style="{ width: pct + '%' }" />
    </div>

    <p v-if="showReason" class="why">{{ plan.reason }}</p>
    <p v-if="plan.relaxed" class="relaxed">
      预算紧，甜度放宽了一点，偏甜的那几样可以换。
    </p>
  </article>
</template>

<style scoped>
.plan {
  margin-top: 8px;
  border: var(--stroke-thin) solid var(--line-soft);
  border-left: 3px solid var(--red);
  border-radius: var(--radius-md) var(--radius-lg) var(--radius-md) var(--radius-lg);
  background: var(--card);
  padding: 10px 13px 12px;
}

.head {
  display: flex;
  align-items: baseline;
  gap: 8px;
  padding-bottom: 7px;
  border-bottom: 1px dashed var(--line);
}

.tag {
  font-family: var(--font-serif);
  font-size: 12px;
  letter-spacing: 0.22em;
  color: var(--red);
}

.people {
  font-size: 11.5px;
  color: var(--ink-2);
}

.from {
  margin-left: auto;
  font-size: 10px;
  color: var(--blue-deep);
  letter-spacing: 0.06em;
}

.lines {
  list-style: none;
  margin: 7px 0 0;
  padding: 0;
}

.lines li {
  display: flex;
  align-items: baseline;
  gap: 7px;
  padding: 3px 0;
  font-size: 12px;
}

.name {
  font-family: var(--font-serif);
  color: var(--ink);
}

.qty {
  font-size: 11px;
  color: var(--ink-3);
}

.price {
  margin-left: auto;
  color: var(--red);
  font-variant-numeric: tabular-nums;
}

.nums {
  display: flex;
  align-items: baseline;
  gap: 10px;
  margin-top: 8px;
  padding-top: 7px;
  border-top: 1px dashed var(--line);
  font-size: 12px;
}

.total {
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}

.rest {
  color: var(--ink-2);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
}

.muted {
  color: var(--ink-3);
}

.bar {
  height: 4px;
  margin-top: 7px;
  border-radius: 999px;
  background: var(--paper-deep);
  overflow: hidden;
}

.fill {
  display: block;
  height: 100%;
  background: var(--red);
  border-radius: 999px;
}

.why {
  margin-top: 8px;
  font-size: 11px;
  line-height: 1.75;
  color: var(--ink-2);
}

.relaxed {
  margin-top: 5px;
  font-size: 10.5px;
  line-height: 1.7;
  color: var(--blue-deep);
}
</style>
