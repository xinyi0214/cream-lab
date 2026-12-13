<script setup>
import { ref, watch } from 'vue'
import { clone, joinTags, splitTags, toItemPayload, validateItem } from './utils'

const ALLERGENS = [
  '乳制品', '蛋', '麸质', '坚果', '花生', '大豆',
  '芒果', '酒精', '肉桂', '咖啡因', '芝麻', '鱼', '甲壳类'
]

const props = defineProps({
  item: { type: Object, required: true },
  categories: { type: Array, default: () => [] },
  busy: { type: Boolean, default: false }
})

const emit = defineEmits(['save', 'cancel'])

const form = ref(clone(props.item))
const tagsText = ref(joinTags(props.item.tags))
const localError = ref('')

watch(() => props.item, (item) => {
  form.value = clone(item)
  tagsText.value = joinTags(item.tags)
  localError.value = ''
})

function addGroup() {
  form.value.specs.push({
    key: '',
    label: '',
    type: 'single',
    default: '',
    max: null,
    options: [{ label: '', delta: 0, kcal_delta: 0 }]
  })
}

function removeGroup(index) {
  form.value.specs.splice(index, 1)
}

function addOption(group) {
  group.options.push({ label: '', delta: 0, kcal_delta: 0 })
}

function removeOption(group, index) {
  group.options.splice(index, 1)
}

function toggleAllergen(name) {
  const list = form.value.allergens || []
  const pos = list.indexOf(name)
  if (pos >= 0) list.splice(pos, 1)
  else list.push(name)
}

function submit() {
  form.value.tags = splitTags(tagsText.value)
  localError.value = validateItem(form.value)
  if (localError.value) return
  emit('save', { id: props.item.id || null, data: toItemPayload(form.value) })
}
</script>

<template>
  <form class="form-card" @submit.prevent="submit">
    <h3>{{ item.id ? `编辑 ${item.name}` : '新增商品' }}</h3>

    <div class="form-grid">
      <label class="field">
        <span>分类</span>
        <select v-model="form.cat" class="select">
          <option v-for="cat in categories" :key="cat.id" :value="cat.id">{{ cat.name }}</option>
        </select>
      </label>
      <label class="field">
        <span>商品名</span>
        <input v-model="form.name" class="input" type="text" />
      </label>
      <label class="field">
        <span>英文名</span>
        <input v-model="form.name_en" class="input" type="text" />
      </label>
      <label class="field">
        <span>价格，元</span>
        <input v-model="form.price" class="input" type="number" min="0" step="0.5" />
      </label>
      <label class="field">
        <span>单位</span>
        <input v-model="form.unit" class="input" type="text" />
      </label>
      <label class="field">
        <span>基础热量，kcal</span>
        <input v-model="form.base_kcal" class="input" type="number" min="0" step="1" />
      </label>
      <label class="field">
        <span>默认库存</span>
        <input v-model="form.stock" class="input" type="number" min="0" step="1" />
      </label>
      <label class="field">
        <span>配方甜感</span>
        <select v-model.number="form.sweet_level" class="select">
          <option :value="1">轻</option>
          <option :value="2">中</option>
          <option :value="3">重</option>
        </select>
      </label>
      <label class="field">
        <span>标签，逗号隔开</span>
        <input v-model="tagsText" class="input" type="text" placeholder="招牌，低糖" />
      </label>
    </div>

    <label class="field">
      <span>描述</span>
      <textarea v-model="form.desc" class="textarea"></textarea>
    </label>

    <label class="field">
      <span>原料</span>
      <textarea v-model="form.ingredients" class="textarea" placeholder="奶油、鸡蛋、面粉"></textarea>
    </label>

    <div class="field">
      <span>过敏原</span>
      <div class="checks">
        <label v-for="name in ALLERGENS" :key="name">
          <input
            type="checkbox"
            :checked="(form.allergens || []).includes(name)"
            @change="toggleAllergen(name)"
          />
          {{ name }}
        </label>
      </div>
    </div>

    <div class="form-card">
      <h3>规格与热量增减</h3>
      <p class="muted">每个规格选项单独写加价和热量增减，一份总热量等于基础热量加选中项之和。</p>
      <div v-for="(group, gi) in form.specs" :key="gi" class="spec-group">
        <div class="row">
          <input v-model="group.key" class="input narrow" type="text" placeholder="key，如 size" />
          <input v-model="group.label" class="input" type="text" placeholder="显示名，如 杯型" />
          <select v-model="group.type" class="select narrow">
            <option value="single">单选</option>
            <option value="multi">多选</option>
          </select>
          <input v-model="group.default" class="input narrow" type="text" placeholder="默认项" />
          <input
            v-if="group.type === 'multi'"
            v-model="group.max"
            class="input narrow"
            type="number"
            min="1"
            placeholder="最多"
          />
          <button class="btn quiet" type="button" @click="removeGroup(gi)">删规格</button>
        </div>
        <div v-for="(option, oi) in group.options" :key="oi" class="row" style="margin-top: 6px">
          <input v-model="option.label" class="input" type="text" placeholder="选项名" />
          <input v-model="option.delta" class="input narrow" type="number" step="0.5" placeholder="加价" />
          <input v-model="option.kcal_delta" class="input narrow" type="number" step="1" placeholder="热量增减" />
          <button class="btn quiet" type="button" @click="removeOption(group, oi)">删</button>
        </div>
        <button class="btn" type="button" style="margin-top: 6px" @click="addOption(group)">加选项</button>
      </div>
      <button class="btn" type="button" style="margin-top: 12px" @click="addGroup">加一组规格</button>
    </div>

    <label class="field">
      <span>上架状态</span>
      <select v-model="form.active" class="select">
        <option :value="true">上架</option>
        <option :value="false">下架</option>
      </select>
    </label>

    <p v-if="localError" class="toast-line bad">{{ localError }}</p>

    <div class="row" style="margin-top: 12px">
      <button class="btn primary" type="submit" :disabled="busy">保存商品</button>
      <button class="btn quiet" type="button" @click="emit('cancel')">取消</button>
    </div>
  </form>
</template>
