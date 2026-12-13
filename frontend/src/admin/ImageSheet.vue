<script setup>
/**
 * 商品图片管理弹层。多图之后一个商品可以有几张，
 * 第一张是列表卡片用的主图。这里管追加、删单张、设主图、全撤。
 */
import { computed, ref } from 'vue'
import { useAdminPanelStore } from '../stores/adminPanel'

const props = defineProps({
  token: { type: String, required: true },
  itemId: { type: String, required: true }
})

const emit = defineEmits(['close'])

const MAX_IMAGES = 5

const panel = useAdminPanelStore()
const fileInput = ref(null)

/** 按 id 从面板数据里取，删图后 panel 重取，这里跟着更新，不用自己同步。 */
const item = computed(() => panel.items.find((row) => row.id === props.itemId) || null)
const shots = computed(() => item.value?.images || [])

function pick() {
  fileInput.value?.click()
}

async function onFiles(event) {
  const files = Array.from(event.target.files || [])
  event.target.value = ''
  for (const file of files) {
    if (!file.type.startsWith('image/')) continue
    await panel.addImage(props.itemId, file, props.token)
  }
}

async function makePrimary(url) {
  await panel.makePrimary(props.itemId, url, props.token)
}

async function removeOne(url) {
  await panel.removeImage(props.itemId, url, props.token)
}

async function clearAll() {
  const ok = window.confirm('把这个商品的图全撤掉？撤完会退回线稿')
  if (!ok) return
  const done = await panel.clearImage(props.itemId, props.token)
  if (done) emit('close')
}
</script>

<template>
  <div class="img-mask" @click.self="emit('close')">
    <section class="img-sheet" role="dialog" aria-modal="true" :aria-label="`${item?.name || ''} 的图片管理`">
      <header class="img-head">
        <div>
          <h3>{{ item?.name || '图片管理' }}</h3>
          <p>最多 {{ MAX_IMAGES }} 张，第一张是列表卡片用的主图</p>
        </div>
        <button class="img-x" type="button" aria-label="关闭" @click="emit('close')">×</button>
      </header>

      <div v-if="!shots.length" class="empty">还没有图，点下面加一张</div>
      <div v-else class="img-grid">
        <figure v-for="(url, index) in shots" :key="url" class="img-cell">
          <img :src="url" :alt="`${item?.name} 第 ${index + 1} 张`" />
          <span v-if="index === 0" class="primary-tag">主图</span>
          <figcaption class="img-actions">
            <button v-if="index !== 0" class="mini" type="button" :disabled="panel.busy" @click="makePrimary(url)">
              设主图
            </button>
            <button class="mini danger" type="button" :disabled="panel.busy" @click="removeOne(url)">
              删
            </button>
          </figcaption>
        </figure>
      </div>

      <footer class="img-foot">
        <span class="muted">{{ shots.length }} / {{ MAX_IMAGES }}</span>
        <span class="spacer"></span>
        <button v-if="shots.length" class="btn quiet" type="button" :disabled="panel.busy" @click="clearAll">
          全撤掉
        </button>
        <button class="btn primary" type="button" :disabled="panel.busy || shots.length >= MAX_IMAGES" @click="pick">
          加一张
        </button>
      </footer>

      <input
        ref="fileInput"
        type="file"
        accept="image/jpeg,image/png,image/webp"
        multiple
        hidden
        @change="onFiles"
      />
    </section>
  </div>
</template>

<style scoped>
.img-mask {
  position: fixed;
  inset: 0;
  z-index: 20;
  background: rgba(52, 44, 36, 0.28);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}

.img-sheet {
  width: min(600px, 100%);
  max-height: 84vh;
  overflow-y: auto;
  background: var(--card);
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: var(--radius-lg);
  padding: 18px 20px 16px;
}

.img-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding-bottom: 12px;
  border-bottom: var(--stroke-thin) dashed var(--line);
}

.img-head h3 {
  font-family: var(--font-serif);
  font-size: 16px;
  color: var(--ink);
}

.img-head p {
  margin-top: 3px;
  font-size: 11px;
  color: var(--ink-3);
  letter-spacing: 0.04em;
}

.img-x {
  font-size: 20px;
  line-height: 1;
  color: var(--ink-3);
  padding: 2px 6px;
}

.img-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
  gap: 10px;
  padding: 14px 0;
}

.img-cell {
  position: relative;
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: var(--radius-sm);
  overflow: hidden;
  background: var(--paper-deep);
}

.img-cell img {
  display: block;
  width: 100%;
  height: 96px;
  object-fit: cover;
}

.primary-tag {
  position: absolute;
  top: 5px;
  left: 5px;
  font-size: 10px;
  color: var(--card);
  background: var(--red);
  border-radius: 999px;
  padding: 1px 7px;
  letter-spacing: 0.04em;
}

.img-actions {
  display: flex;
  gap: 5px;
  padding: 5px 6px;
}

.mini {
  flex: 1;
  font-size: 10.5px;
  color: var(--ink-2);
  border: var(--stroke-thin) solid var(--line);
  border-radius: 6px;
  padding: 3px 0;
  background: var(--card);
}

.mini:hover:not(:disabled) {
  color: var(--red);
  border-color: var(--red);
}

.mini.danger:hover:not(:disabled) {
  color: var(--card);
  background: var(--red);
}

.mini:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.img-foot {
  display: flex;
  align-items: center;
  gap: 10px;
  padding-top: 12px;
  border-top: var(--stroke-thin) dashed var(--line);
}

.img-foot .spacer {
  flex: 1;
}
</style>
