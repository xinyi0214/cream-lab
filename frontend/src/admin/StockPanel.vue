<script setup>
import { ref } from 'vue'
import { useAdminPanelStore } from '../stores/adminPanel'
import { describeSpecKey } from './utils'

const props = defineProps({
  token: { type: String, required: true }
})

const panel = useAdminPanelStore()
const edits = ref({})
const newKeys = ref({})

function keyOf(row) {
  return `${row.item_id}|${row.spec_key}`
}

function qtyOf(row) {
  const key = keyOf(row)
  return Object.prototype.hasOwnProperty.call(edits.value, key) ? edits.value[key] : row.qty
}

function setQty(row, value) {
  edits.value[keyOf(row)] = Number(value)
}

async function save(row) {
  const key = keyOf(row)
  const qty = edits.value[key]
  if (qty === undefined || qty === null || Number.isNaN(qty)) return
  const ok = await panel.saveStock(row.item_id, row.spec_key, qty, props.token)
  if (ok) delete edits.value[key]
}

async function addRow(itemId) {
  const raw = (newKeys.value[itemId] || '').trim()
  if (!raw) return
  const ok = await panel.saveStock(itemId, raw, 0, props.token)
  if (ok) newKeys.value[itemId] = ''
}

function specHint(item) {
  return (item.specs || [])
    .map((group) => `${group.key}:${group.options.map((option) => option.label).join('+')}`)
    .join(' | ')
}

function groupedRows(itemId) {
  return panel.rowsFor(itemId)
}
</script>

<template>
  <section class="panel">
    <div class="toolbar">
      <span class="muted">库存按规格存，套餐扣成员商品，不单独设库存</span>
      <span class="spacer"></span>
      <span class="muted">共 {{ panel.stockRows.length }} 行</span>
    </div>

    <div v-if="!panel.items.length" class="empty">还没有商品</div>
    <div v-for="item in panel.items" :key="item.id" class="stock-group">
      <h3>{{ item.name }} <span class="muted">{{ item.id }}</span></h3>
      <p v-if="specHint(item)" class="muted">规格参考：{{ specHint(item) }}</p>
      <p v-else class="muted">没有规格，只有默认库存</p>

      <div v-for="row in groupedRows(item.id)" :key="keyOf(row)" class="stock-row">
        <span>{{ describeSpecKey(row.spec_key) }}</span>
        <input
          class="input narrow"
          type="number"
          min="0"
          :value="qtyOf(row)"
          @input="setQty(row, $event.target.value)"
        />
        <button class="btn" type="button" :disabled="panel.busy" @click="save(row)">保存</button>
      </div>

      <div class="row" style="margin-top: 10px">
        <input
          v-model="newKeys[item.id]"
          class="input"
          type="text"
          placeholder="新增规格库存，格式 key:选项，多组用竖线隔开"
        />
        <button class="btn" type="button" :disabled="panel.busy" @click="addRow(item.id)">加一行</button>
      </div>
    </div>
  </section>
</template>
