<script setup>
/**
 * 后台评价管理。看全部评价、按商品筛、回复、删除。
 * 删除会连带把这条评价用过的图一起清掉，服务端做，这里不用管文件。
 */
import { computed, onMounted, ref } from 'vue'
import { useAdminPanelStore } from '../stores/adminPanel'
import { useAdminReviewStore } from '../stores/adminReviews'

const props = defineProps({
  token: { type: String, required: true }
})

const panel = useAdminPanelStore()
const reviews = useAdminReviewStore()

const nameMap = computed(() => {
  const map = {}
  for (const item of panel.items) map[item.id] = item.name
  return map
})

const replying = ref(0)
const replyText = ref('')

onMounted(() => reviews.load(props.token))

function changeFilter(event) {
  reviews.setFilter(event.target.value)
  reviews.load(props.token)
}

function startReply(row) {
  replying.value = row.id
  replyText.value = row.reply || ''
}

async function saveReply(row) {
  const ok = await reviews.reply(row.id, replyText.value, props.token)
  if (ok) replying.value = 0
}

async function clearReply(row) {
  replyText.value = ''
  const ok = await reviews.reply(row.id, '', props.token)
  if (ok) replying.value = 0
}

async function remove(row) {
  const extra = row.images?.length ? `连带 ${row.images.length} 张图一起删。` : ''
  if (!window.confirm(`删掉这条评价？${extra}`)) return
  await reviews.remove(row.id, props.token)
}

function stars(n) {
  return '★'.repeat(n) + '☆'.repeat(Math.max(0, 5 - n))
}

function when(value) {
  return (value || '').replace('T', ' ').slice(0, 16)
}
</script>

<template>
  <section class="panel">
    <div class="toolbar">
      <span class="muted">共 {{ reviews.rows.length }} 条评价</span>
      <span class="spacer"></span>
      <label class="filter">
        <span class="muted">只看</span>
        <select class="select" :value="reviews.filter" @change="changeFilter">
          <option value="">全部商品</option>
          <option v-for="item in panel.items" :key="item.id" :value="item.id">{{ item.name }}</option>
        </select>
      </label>
    </div>

    <div v-if="reviews.loading" class="empty">正在读评价...</div>
    <div v-else-if="!reviews.rows.length" class="empty">还没有评价</div>
    <div v-else class="review-cards">
      <article v-for="row in reviews.rows" :key="row.id" class="review-card">
        <div class="rc-head">
          <strong>{{ nameMap[row.item_id] || row.item_id }}</strong>
          <span class="rc-stars" :aria-label="`${row.rating} 星`">{{ stars(row.rating) }}</span>
          <span class="muted">{{ row.order_no }}</span>
          <span class="muted">{{ when(row.created_at) }}</span>
          <span class="spacer"></span>
          <button class="btn quiet" type="button" :disabled="reviews.busy" @click="remove(row)">删除</button>
        </div>

        <p v-if="row.content" class="rc-text">{{ row.content }}</p>
        <p v-else class="rc-text muted">只打了星，没写字</p>

        <div v-if="row.images?.length" class="rc-shots">
          <img
            v-for="url in row.images"
            :key="url"
            :src="url"
            :alt="`${nameMap[row.item_id] || row.item_id} 的评价图`"
          />
        </div>

        <p v-if="row.reply && replying !== row.id" class="rc-reply">
          <span class="rc-reply-tag">已回复</span>{{ row.reply }}
        </p>

        <div v-if="replying === row.id" class="rc-edit">
          <textarea
            v-model="replyText"
            class="textarea"
            rows="2"
            maxlength="200"
            placeholder="给顾客回一句"
          />
          <div class="rc-edit-actions">
            <button class="btn" type="button" @click="replying = 0">取消</button>
            <button v-if="row.reply" class="btn quiet" type="button" :disabled="reviews.busy" @click="clearReply(row)">
              撤掉回复
            </button>
            <button class="btn primary" type="button" :disabled="reviews.busy" @click="saveReply(row)">保存</button>
          </div>
        </div>
        <button v-else class="btn rc-reply-btn" type="button" @click="startReply(row)">
          {{ row.reply ? '改回复' : '回复' }}
        </button>
      </article>
    </div>
  </section>
</template>

<style scoped>
.filter {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.filter .select {
  width: auto;
  min-width: 110px;
}

.review-cards {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.review-card {
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: var(--radius-md);
  padding: 12px 14px;
  background: rgba(255, 253, 250, 0.7);
}

.rc-head {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.rc-head strong {
  font-family: var(--font-serif);
  font-size: 13.5px;
  color: var(--ink);
}

.rc-head .spacer {
  flex: 1;
}

.rc-stars {
  font-size: 12px;
  color: var(--red);
  letter-spacing: 0.06em;
}

.rc-text {
  margin-top: 7px;
  font-size: 12.5px;
  line-height: 1.75;
  color: var(--ink-2);
}

.rc-shots {
  display: flex;
  gap: 6px;
  margin-top: 8px;
  flex-wrap: wrap;
}

.rc-shots img {
  width: 62px;
  height: 62px;
  object-fit: cover;
  border-radius: 8px;
  border: var(--stroke-thin) solid var(--line-soft);
}

.rc-reply {
  margin-top: 8px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--ink-2);
  background: var(--red-soft);
  border-left: 2px solid var(--red);
  border-radius: 0 6px 6px 0;
  padding: 6px 9px;
}

.rc-reply-tag {
  display: inline-block;
  margin-right: 6px;
  font-size: 10px;
  color: var(--red);
  letter-spacing: 0.04em;
}

.rc-reply-btn {
  margin-top: 8px;
}

.rc-edit {
  margin-top: 8px;
}

.rc-edit-actions {
  display: flex;
  justify-content: flex-end;
  gap: 6px;
  margin-top: 6px;
}
</style>
