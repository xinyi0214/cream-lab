<script setup>
import { computed, ref } from 'vue'
import { useAdminPanelStore } from '../stores/adminPanel'
import { blankItem, clone } from './utils'
import ItemForm from './ItemForm.vue'
import ImageSheet from './ImageSheet.vue'

const props = defineProps({
  token: { type: String, required: true }
})

const panel = useAdminPanelStore()
const draft = ref(null)
const imageTarget = ref('')

const catName = computed(() => {
  const map = {}
  for (const cat of panel.categories) map[cat.id] = cat.name
  return map
})

function startNew() {
  draft.value = blankItem(panel.categories[0]?.id || '')
}

function startEdit(item) {
  draft.value = clone(item)
}

function cancel() {
  draft.value = null
}

function qtyText(item) {
  const qty = panel.defaultQty(item.id)
  return qty === null ? item.stock : qty
}

function shotCount(item) {
  return (item.images || []).length
}

async function save(payload) {
  const ok = await panel.saveItem(payload.id, payload.data, props.token)
  if (ok) draft.value = null
}
</script>

<template>
  <section class="panel">
    <div class="toolbar">
      <button class="btn primary" type="button" @click="startNew">新增商品</button>
      <span class="muted">共 {{ panel.items.length }} 道，含已下架</span>
      <span class="spacer"></span>
      <span class="muted">库存改具体规格请到库存页</span>
    </div>

    <ItemForm
      v-if="draft"
      :item="draft"
      :categories="panel.categories"
      :busy="panel.busy"
      @save="save"
      @cancel="cancel"
    />

    <div v-if="!panel.items.length" class="empty">还没有商品</div>
    <template v-else>
      <div class="list-head">
        <span>商品</span>
        <span>分类</span>
        <span>价格</span>
        <span>基础热量</span>
        <span>默认库存</span>
        <span>状态</span>
        <span>操作</span>
      </div>
      <div v-for="item in panel.items" :key="item.id" class="list-row">
        <span class="row">
          <img v-if="item.image" :src="item.image" :alt="item.name" class="thumb" />
          {{ item.name }}
          <span class="muted">{{ item.id }}</span>
        </span>
        <span class="muted">{{ catName[item.cat] || item.cat }}</span>
        <span>¥{{ item.price }}</span>
        <span>{{ item.base_kcal }} kcal</span>
        <span>{{ qtyText(item) }}</span>
        <span>
          <span class="badge" :class="{ on: item.active }">{{ item.active ? '上架' : '下架' }}</span>
        </span>
        <span class="actions">
          <button class="btn" type="button" :disabled="panel.busy" @click="startEdit(item)">编辑</button>
          <button class="btn" type="button" :disabled="panel.busy" @click="panel.toggleItem(item.id, !item.active, token)">
            {{ item.active ? '下架' : '上架' }}
          </button>
          <button class="btn" type="button" :disabled="panel.busy" @click="imageTarget = item.id">
            图片 {{ shotCount(item) }}
          </button>
        </span>
      </div>
    </template>

    <ImageSheet
      v-if="imageTarget"
      :token="token"
      :item-id="imageTarget"
      @close="imageTarget = ''"
    />
  </section>
</template>
