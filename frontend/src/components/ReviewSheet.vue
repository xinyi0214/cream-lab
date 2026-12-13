<script setup>
/**
 * 评价弹层。下单成功后从结算页进来，订单里每样商品一行。
 * 星级必选、文字选填、图最多三张，想评哪样评哪样，不评也行。
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { writeReview, uploadReviewImage } from '../api/client'
import { pendingReviews, reviewDrafts } from '../utils/review'

const props = defineProps({
  order: { type: Object, default: null }
})

const emit = defineEmits(['close', 'done'])

const MAX_IMAGES = 3

const drafts = ref([])
const submitting = ref(false)
const error = ref('')
const finished = ref(0)

watch(
  () => props.order?.order_no,
  () => {
    drafts.value = reviewDrafts(props.order)
    finished.value = 0
    error.value = ''
  },
  { immediate: true }
)

const pending = computed(() => pendingReviews(drafts.value))

function setRating(draft, value) {
  if (draft.done) return
  // 再点同一颗星就撤掉，手滑点错能改
  draft.rating = draft.rating === value ? 0 : value
}

function pickFiles(draft, event) {
  const files = Array.from(event.target.files || [])
  event.target.value = ''
  for (const file of files) {
    if (draft.picked.length >= MAX_IMAGES) break
    if (!file.type.startsWith('image/')) continue
    draft.picked.push({ file, url: URL.createObjectURL(file) })
  }
}

function dropImage(draft, index) {
  const [gone] = draft.picked.splice(index, 1)
  if (gone) URL.revokeObjectURL(gone.url)
}

function cleanup() {
  for (const draft of drafts.value) {
    for (const shot of draft.picked) URL.revokeObjectURL(shot.url)
  }
}

onBeforeUnmount(cleanup)

async function submit() {
  if (submitting.value) return
  const todo = pending.value
  if (!todo.length) {
    error.value = '至少给一样打个星再提交'
    return
  }

  submitting.value = true
  error.value = ''
  try {
    for (const draft of todo) {
      const review = await writeReview({
        order_no: props.order.order_no,
        item_id: draft.item_id,
        rating: draft.rating,
        content: draft.content
      })
      for (const shot of draft.picked) {
        await uploadReviewImage(review.id, shot.file)
      }
      draft.done = true
      finished.value += 1
    }
    emit('done')
  } catch (err) {
    error.value = err.message || '提交没成功，再试一次'
  } finally {
    submitting.value = false
  }
}

function close() {
  cleanup()
  emit('close')
}
</script>

<template>
  <div v-if="order" class="mask" @click.self="close">
    <section class="sheet" role="dialog" aria-modal="true" aria-label="给这一单打个分">
      <header class="head">
        <div>
          <h2>吃着怎么样</h2>
          <p class="sub">{{ order.order_no }} · 想评哪样评哪样，不评也行</p>
        </div>
        <button type="button" class="x" aria-label="关闭" @click="close">×</button>
      </header>

      <ul class="list">
        <li v-for="draft in drafts" :key="draft.item_id" class="row" :class="{ done: draft.done }">
          <div class="row-head">
            <span class="name">{{ draft.name }}</span>
            <span v-if="draft.done" class="done-tag">已评</span>
          </div>

          <div class="stars" role="group" :aria-label="`给 ${draft.name} 打星`">
            <button
              v-for="n in 5"
              :key="n"
              type="button"
              class="star"
              :class="{ on: draft.rating >= n }"
              :disabled="draft.done"
              :aria-label="`${n} 星`"
              @click="setRating(draft, n)"
            >★</button>
          </div>

          <template v-if="!draft.done && draft.rating > 0">
            <textarea
              v-model="draft.content"
              class="text"
              rows="2"
              maxlength="200"
              placeholder="想说的话，选填"
            />
            <div class="shots">
              <figure v-for="(shot, index) in draft.picked" :key="shot.url" class="shot">
                <img :src="shot.url" :alt="`${draft.name} 的评价图`" />
                <button type="button" class="drop" aria-label="撤掉这张" @click="dropImage(draft, index)">×</button>
              </figure>
              <label v-if="draft.picked.length < MAX_IMAGES" class="add-shot">
                <input type="file" accept="image/*" multiple hidden @change="pickFiles(draft, $event)" />
                <span>加图</span>
              </label>
            </div>
          </template>
        </li>
      </ul>

      <p v-if="error" class="err">{{ error }}</p>

      <footer class="foot">
        <span class="count">{{ finished }} 样已评</span>
        <button type="button" class="primary" :disabled="submitting || !pending.length" @click="submit">
          {{ submitting ? '正在提交…' : '提交评价' }}
        </button>
      </footer>
    </section>
  </div>
</template>

<style scoped>
.mask {
  position: fixed;
  inset: 0;
  z-index: 46;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  padding-bottom: 18px;
  background: rgba(52, 44, 36, 0.22);
}

.sheet {
  width: min(560px, calc(100% - 32px));
  max-height: 84vh;
  overflow-y: auto;
  background: var(--card);
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: 24px 18px 24px 18px;
  padding: 18px 20px 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.head h2 {
  font-family: var(--font-serif);
  font-size: 17px;
  color: var(--ink);
  font-weight: 500;
}

.sub {
  margin-top: 3px;
  font-size: 11px;
  color: var(--ink-3);
  letter-spacing: 0.02em;
}

.x {
  font-size: 20px;
  line-height: 1;
  color: var(--ink-3);
  padding: 2px 6px;
}

.list {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.row {
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: 14px 10px 14px 10px;
  padding: 10px 12px;
  background: rgba(255, 253, 250, 0.6);
}

.row.done {
  opacity: 0.7;
  border-style: dashed;
}

.row-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.name {
  font-family: var(--font-serif);
  font-size: 13.5px;
  color: var(--ink);
}

.done-tag {
  font-size: 10px;
  color: var(--ink-3);
  border: 1px solid var(--line);
  border-radius: 999px;
  padding: 1px 7px;
}

.stars {
  display: flex;
  gap: 2px;
  margin-top: 6px;
}

.star {
  font-size: 20px;
  line-height: 1;
  color: var(--line);
  padding: 1px 2px;
  transition: color 0.12s ease, transform 0.12s ease;
}

.star.on {
  color: var(--red);
}

.star:hover:not(:disabled) {
  transform: scale(1.12);
}

.star:disabled {
  cursor: default;
}

.text {
  margin-top: 8px;
  width: 100%;
  padding: 8px 10px;
  font-family: inherit;
  font-size: 12.5px;
  color: var(--ink);
  background: #fbf7ee;
  border: 1px dashed var(--line);
  border-radius: 10px 8px 10px 8px;
  resize: none;
  line-height: 1.6;
}

.text::placeholder {
  color: var(--ink-3);
}

.shots {
  display: flex;
  gap: 8px;
  margin-top: 8px;
  flex-wrap: wrap;
}

.shot {
  position: relative;
  width: 64px;
  height: 64px;
  border-radius: 8px;
  overflow: hidden;
  border: var(--stroke-thin) solid var(--line-soft);
}

.shot img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.drop {
  position: absolute;
  top: 1px;
  right: 1px;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: rgba(58, 46, 40, 0.72);
  color: #fff;
  font-size: 12px;
  line-height: 1;
  display: grid;
  place-items: center;
}

.add-shot {
  width: 64px;
  height: 64px;
  border: 1px dashed var(--line);
  border-radius: 8px;
  display: grid;
  place-items: center;
  font-size: 11px;
  color: var(--ink-3);
  cursor: pointer;
}

.add-shot:hover {
  color: var(--red);
  border-color: var(--red);
}

.err {
  font-size: 12px;
  color: var(--red);
  border-left: 3px solid var(--red);
  padding-left: 8px;
}

.foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  border-top: 1px dashed var(--line);
  padding-top: 12px;
}

.count {
  font-size: 11.5px;
  color: var(--ink-3);
}

.primary {
  background: var(--red);
  color: var(--card);
  border-radius: 14px;
  padding: 10px 22px;
  font-size: 13px;
  letter-spacing: 0.06em;
}

.primary:disabled {
  background: var(--line);
  cursor: not-allowed;
}

@media (max-width: 560px) {
  .sheet {
    padding: 14px 16px 14px;
  }
}
</style>
