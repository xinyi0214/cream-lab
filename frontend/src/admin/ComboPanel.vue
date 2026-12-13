<script setup>
import { computed, ref, watch } from 'vue'
import { useAdminPanelStore } from '../stores/adminPanel'
import { blankCombo, clone, joinTags, splitTags, toComboPayload, validateCombo } from './utils'

const props = defineProps({
  token: { type: String, required: true }
})

const panel = useAdminPanelStore()
const draft = ref(null)
const tagsText = ref('')
const localError = ref('')
const fileInput = ref(null)
const uploadTarget = ref('')

const sellable = computed(() => panel.items.filter((item) => item.active))

watch(() => draft.value, (value) => {
  tagsText.value = value ? joinTags(value.tags) : ''
  localError.value = ''
})

function startNew() {
  draft.value = blankCombo()
}

function startEdit(combo) {
  draft.value = clone(combo)
}

function addPick() {
  draft.value.items.push({ item_id: sellable.value[0]?.id || '', qty: 1 })
}

function removePick(index) {
  draft.value.items.splice(index, 1)
}

async function save() {
  draft.value.tags = splitTags(tagsText.value)
  localError.value = validateCombo(draft.value)
  if (localError.value) return
  const id = draft.value.id || null
  const ok = await panel.saveCombo(id, toComboPayload(draft.value), props.token)
  if (ok) draft.value = null
}

function itemName(id) {
  return panel.items.find((item) => item.id === id)?.name || id
}

function askUpload(combo) {
  uploadTarget.value = combo.id
  fileInput.value?.click()
}

async function onFile(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  const target = uploadTarget.value
  uploadTarget.value = ''
  if (!file || !target) return
  await panel.swapImage(target, file, props.token)
}
</script>

<template>
  <section class="panel">
    <div class="toolbar">
      <button class="btn primary" type="button" @click="startNew">新增套餐</button>
      <span class="muted">共 {{ panel.combos.length }} 组，库存从成员商品扣</span>
    </div>

    <form v-if="draft" class="form-card" @submit.prevent="save">
      <h3>{{ draft.id ? `编辑 ${draft.name}` : '新增套餐' }}</h3>
      <div class="form-grid">
        <label class="field">
          <span>套餐名</span>
          <input v-model="draft.name" class="input" type="text" />
        </label>
        <label class="field">
          <span>英文名</span>
          <input v-model="draft.name_en" class="input" type="text" />
        </label>
        <label class="field">
          <span>标签，逗号隔开</span>
          <input v-model="tagsText" class="input" type="text" />
        </label>
        <label class="field">
          <span>上架状态</span>
          <select v-model="draft.active" class="select">
            <option :value="true">上架</option>
            <option :value="false">下架</option>
          </select>
        </label>
      </div>
      <label class="field">
        <span>描述</span>
        <textarea v-model="draft.desc" class="textarea"></textarea>
      </label>

      <div class="field">
        <span>套餐成员</span>
        <div v-for="(pick, index) in draft.items" :key="index" class="row">
          <select v-model="pick.item_id" class="select">
            <option v-for="item in sellable" :key="item.id" :value="item.id">
              {{ item.name }} · ¥{{ item.price }}
            </option>
          </select>
          <input v-model.number="pick.qty" class="input narrow" type="number" min="1" />
          <button class="btn quiet" type="button" @click="removePick(index)">删</button>
        </div>
        <button class="btn" type="button" style="margin-top: 8px" @click="addPick">加一样</button>
      </div>

      <p v-if="localError" class="toast-line bad">{{ localError }}</p>
      <div class="row" style="margin-top: 12px">
        <button class="btn primary" type="submit" :disabled="panel.busy">保存套餐</button>
        <button class="btn quiet" type="button" @click="draft = null">取消</button>
      </div>
    </form>

    <input
      ref="fileInput"
      type="file"
      accept="image/jpeg,image/png,image/webp"
      hidden
      @change="onFile"
    />

    <div v-if="!panel.combos.length" class="empty">还没有套餐</div>
    <template v-else>
      <div class="list-head">
        <span>套餐</span>
        <span>成员</span>
        <span>原价</span>
        <span>套餐价</span>
        <span>状态</span>
        <span>操作</span>
        <span>图片</span>
      </div>
      <div v-for="combo in panel.combos" :key="combo.id" class="list-row">
        <span class="row">
          <img v-if="combo.image" :src="combo.image" :alt="combo.name" class="thumb" />
          {{ combo.name }}
          <span class="muted">{{ combo.id }}</span>
        </span>
        <span class="muted">{{ combo.items.map((pick) => itemName(pick.item_id)).join('、') }}</span>
        <span>¥{{ combo.list_price }}</span>
        <span>¥{{ combo.final_price }}</span>
        <span>
          <span class="badge" :class="{ on: combo.active }">{{ combo.active ? '上架' : '下架' }}</span>
        </span>
        <span class="actions">
          <button class="btn" type="button" :disabled="panel.busy" @click="startEdit(combo)">编辑</button>
          <button class="btn" type="button" :disabled="panel.busy" @click="panel.toggleCombo(combo.id, !combo.active, token)">
            {{ combo.active ? '下架' : '上架' }}
          </button>
        </span>
        <span class="actions">
          <button class="btn" type="button" :disabled="panel.busy" @click="askUpload(combo)">
            {{ combo.image ? '换图' : '传图' }}
          </button>
          <button v-if="combo.image" class="btn quiet" type="button" :disabled="panel.busy" @click="panel.clearImage(combo.id, token)">
            撤图
          </button>
        </span>
      </div>
    </template>
  </section>
</template>
