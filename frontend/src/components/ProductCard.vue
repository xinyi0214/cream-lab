<script setup>
import FoodArt from './FoodArt.vue'
import { formatMoney } from '../utils/price'

const props = defineProps({
  item: { type: Object, required: true },
  icon: { type: String, default: 'cake' }
})

defineEmits(['add'])

const priceText = formatMoney(props.item.price)
</script>

<template>
  <article class="card">
    <div class="art">
      <img v-if="item.image" :src="item.image" :alt="item.name" class="photo" />
      <FoodArt v-else :name="icon" />
    </div>

    <div class="tags">
      <span v-for="tag in item.tags" :key="tag" class="tag">{{ tag }}</span>
    </div>

    <h3 class="name">{{ item.name }}</h3>
    <p class="desc">{{ item.desc }}</p>

    <div class="foot">
      <span class="price">
        {{ priceText }}<em>/{{ item.unit }}</em>
      </span>
      <button class="add" type="button" :aria-label="`添加 ${item.name}`" @click="$emit('add', item)">
        +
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
  height: 104px;
  margin-bottom: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.art :deep(svg) {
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

@media (max-width: 560px) {
  .card {
    padding: 12px 14px 12px;
  }

  .art {
    height: 86px;
    margin-bottom: 8px;
  }

  .art :deep(svg) {
    width: 76px;
    height: 76px;
  }

  .desc {
    min-height: 0;
  }
}
</style>
