<script setup>
import FoodArt from './FoodArt.vue'
import { formatMoney } from '../utils/money'
import { isSoldOut } from '../utils/nutrition'

const props = defineProps({
  item: { type: Object, required: true },
  icon: { type: String, default: 'cake' }
})

defineEmits(['add', 'detail'])

const priceText = formatMoney(props.item.price)
const soldOut = isSoldOut(props.item)
const kcal = Number(props.item.base_kcal) || 0
</script>

<template>
  <article class="card" :class="{ sold: soldOut }">
    <div class="art">
      <button type="button" class="open-detail" aria-label="查看详情" @click="$emit('detail', item)">
        <img v-if="item.image" :src="item.image" :alt="item.name" class="photo" />
        <FoodArt v-else :name="icon" />
      </button>
    </div>

    <div class="tags">
      <span v-for="tag in item.tags" :key="tag" class="tag">{{ tag }}</span>
    </div>

    <h3 class="name">
      <button type="button" class="name-link" @click="$emit('detail', item)">{{ item.name }}</button>
    </h3>
    <p v-if="item.name_en" class="name-en">{{ item.name_en }}</p>
    <p class="desc">{{ item.desc }}</p>

    <p class="allergens" :class="{ none: !item.allergens?.length }">
      <template v-if="item.allergens?.length">含 {{ item.allergens.join('、') }}</template>
      <template v-else>未标注过敏原</template>
    </p>

    <div class="foot">
      <span class="price">
        {{ priceText }}<em>/{{ item.unit }}</em>
        <em v-if="kcal" class="kcal">· {{ kcal }} kcal</em>
      </span>
      <button
        class="add"
        type="button"
        :disabled="soldOut"
        :aria-label="soldOut ? `${item.name} 已售罄` : `添加 ${item.name}`"
        @click="$emit('add', item)"
      >
        {{ soldOut ? '售罄' : '+' }}
      </button>
    </div>
  </article>
</template>

<style scoped>
.card {
  display: flex;
  flex-direction: column;
  background: var(--card);
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: 24px 16px 24px 16px;
  padding: 16px 16px 14px;
  transition: transform 0.16s ease, border-color 0.16s ease;
}

.card:hover {
  transform: translateY(-2px);
  border-color: rgba(163, 43, 43, 0.4);
}

.art {
  position: relative;
  height: 104px;
  margin-bottom: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.open-detail {
  width: 100%;
  height: 100%;
  display: grid;
  place-items: center;
  padding: 0;
  border: none;
  background: transparent;
  cursor: zoom-in;
}

.name-link {
  font: inherit;
  letter-spacing: inherit;
  color: inherit;
  border: none;
  background: transparent;
  padding: 0;
  text-align: left;
  cursor: pointer;
}

.name-link:hover {
  color: var(--red);
}

.open-detail :deep(svg) {
  width: 92px;
  height: 92px;
}

.photo {
  width: 100%;
  height: 100%;
  object-fit: cover;
  border-radius: 18px 12px 18px 12px;
}

.tags {
  display: flex;
  gap: 5px;
  margin-bottom: 6px;
  min-height: 18px;
}

.tag {
  font-size: 10.5px;
  color: var(--red);
  border: 1px solid var(--line-soft);
  border-radius: 8px;
  padding: 1px 6px;
  line-height: 1.6;
}

.name {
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

.desc {
  margin-top: 6px;
  font-size: 11.5px;
  line-height: 1.75;
  color: var(--ink-2);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  min-height: 40px;
}

.allergens {
  margin-top: 8px;
  font-size: 10.5px;
  line-height: 1.6;
  color: var(--ink-3);
  letter-spacing: 0.02em;
  border-top: var(--stroke-thin) dashed var(--line);
  padding-top: 6px;
}

.allergens.none {
  color: rgba(120, 108, 96, 0.6);
}

.foot {
  margin-top: auto;
  padding-top: 10px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.price {
  font-family: var(--font-serif);
  font-size: 17px;
  color: var(--red);
}

.price em {
  font-style: normal;
  font-size: 11px;
  color: var(--ink-3);
  margin-left: 1px;
}

.price .kcal {
  margin-left: 3px;
  font-size: 10.5px;
}

.add {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  border: 1.5px solid var(--red);
  color: var(--red);
  font-size: 17px;
  line-height: 1;
  display: grid;
  place-items: center;
  background: transparent;
  transition: background 0.16s ease, color 0.16s ease;
}

.add:hover {
  background: var(--red);
  color: var(--card);
}

.card.sold .add {
  width: auto;
  padding: 0 10px;
  font-size: 11px;
  color: var(--ink-3);
  border-color: var(--line);
  cursor: not-allowed;
}

.card.sold .add:hover {
  background: transparent;
  color: var(--ink-3);
}

.card.sold .photo,
.card.sold .art :deep(svg) {
  filter: grayscale(0.6) opacity(0.7);
}

@media (max-width: 560px) {
  .card {
    padding: 12px 14px 12px;
  }

  .art {
    height: 86px;
    margin-bottom: 8px;
  }

  .open-detail :deep(svg) {
    width: 76px;
    height: 76px;
  }

  .desc {
    min-height: 0;
  }
}
</style>
