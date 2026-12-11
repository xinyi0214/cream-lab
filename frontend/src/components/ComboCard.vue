<script setup>
/*
 * 套餐卡。套餐在购物车里不存在，点一下由服务端展开成几行真实商品。
 * 卡片上的原价、套餐价、省多少都由后端算好，这里只显示。
 *
 * 成员图默认收起：卡片只留套餐自己那张主图，点开才横向滑出成员小图。
 * 套餐没有规格可选，所以不需要弹层，就地展开一层就够。
 */
import { computed, ref } from 'vue'
import { formatMoney } from '../utils/money'

const props = defineProps({
  combo: { type: Object, required: true },
  lines: { type: Array, default: () => [] }
})

defineEmits(['add'])

const open = ref(false)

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
    <button
      type="button"
      class="art"
      :aria-expanded="open"
      :aria-label="`${open ? '收起' : '展开'}套餐 ${combo.name} 的内容`"
      @click="open = !open"
    >
      <img v-if="combo.image" :src="combo.image" :alt="combo.name" class="photo" />
      <span v-else class="placeholder">套餐</span>
      <span class="more">{{ open ? '收起' : '看内容' }}</span>
    </button>

    <div class="top">
      <h3>{{ combo.name }}</h3>
      <span class="save">省 {{ saveText }}</span>
    </div>
    <p v-if="combo.name_en" class="name-en">{{ combo.name_en }}</p>

    <p class="desc">{{ combo.desc }}</p>
    <p class="contents">{{ contentText }}</p>

    <!-- 展开后横向滑出成员小图，点图不触发加购，避免误触 -->
    <div v-if="open" class="members">
      <figure v-for="line in lines" :key="line.id" class="member">
        <img v-if="line.image" :src="line.image" :alt="line.name" loading="lazy" />
        <span v-else class="member-empty">{{ line.name.slice(0, 1) }}</span>
        <figcaption>{{ line.name }} ×{{ line.qty }}</figcaption>
      </figure>
    </div>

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
  padding: 12px 12px 16px;
  transition: transform 0.16s ease, border-color 0.16s ease;
}

.combo:hover {
  transform: translateY(-2px);
  border-color: rgba(163, 43, 43, 0.4);
}

.art {
  position: relative;
  width: 100%;
  height: 132px;
  margin-bottom: 10px;
  padding: 0;
  border-radius: 18px 12px 18px 12px;
  overflow: hidden;
  background: var(--paper);
  border: none;
}

.photo {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.placeholder {
  display: grid;
  place-items: center;
  width: 100%;
  height: 100%;
  font-family: var(--font-serif);
  font-size: 13px;
  letter-spacing: 0.2em;
  color: var(--ink-3);
}

.more {
  position: absolute;
  right: 8px;
  bottom: 8px;
  font-size: 10.5px;
  color: var(--ink);
  background: rgba(255, 253, 250, 0.9);
  border: 1px solid rgba(163, 43, 43, 0.35);
  border-radius: 8px;
  padding: 2px 7px;
  letter-spacing: 0.04em;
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

.name-en {
  margin-top: 2px;
  font-size: 10.5px;
  line-height: 1.6;
  letter-spacing: 0.08em;
  color: var(--ink-3);
  font-style: italic;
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

.members {
  display: flex;
  gap: 8px;
  margin-top: 8px;
  overflow-x: auto;
  padding-bottom: 4px;
  scrollbar-width: thin;
}

.member {
  flex: 0 0 auto;
  width: 74px;
  margin: 0;
  text-align: center;
}

.member img,
.member-empty {
  width: 74px;
  height: 58px;
  border-radius: 10px 8px 10px 8px;
  object-fit: cover;
  display: block;
  border: var(--stroke-thin) solid var(--line-soft);
}

.member-empty {
  display: grid;
  place-items: center;
  font-family: var(--font-serif);
  font-size: 18px;
  color: var(--ink-3);
  background: var(--paper);
}

.member figcaption {
  margin-top: 3px;
  font-size: 10px;
  line-height: 1.4;
  color: var(--ink-2);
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
