<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useAdminStore } from '../stores/admin'
import { useAdminPanelStore } from '../stores/adminPanel'
import ItemPanel from './ItemPanel.vue'
import ComboPanel from './ComboPanel.vue'
import StockPanel from './StockPanel.vue'
import ReviewPanel from './ReviewPanel.vue'
import './admin.css'

const admin = useAdminStore()
const panel = useAdminPanelStore()

const password = ref('')
const tab = ref('items')

const message = computed(() => panel.error || admin.error || panel.notice || admin.notice)
const bad = computed(() => !!(panel.error || admin.error))

watch(() => [panel.notice, panel.error, admin.notice, admin.error], () => {
  if (!message.value) return
  clearTimeout(timer)
  timer = setTimeout(() => {
    panel.clearNotice()
    admin.clearNotice()
  }, 3200)
})
let timer = null

onMounted(async () => {
  const resumed = await admin.resume()
  if (resumed) await panel.load(admin.token)
})

async function login() {
  if (await admin.enter(password.value)) {
    password.value = ''
    await panel.load(admin.token)
  }
}

function logout() {
  clearTimeout(timer)
  admin.exit()
}
</script>

<template>
  <main class="admin-page">
    <form v-if="!admin.active" class="login-card" @submit.prevent="login">
      <h2>奶油研究所 · 后台</h2>
      <p>上架商品、改热量和库存都在这里。口令从服务端环境变量读取，不写在代码里。</p>
      <label class="field">
        <span>管理员口令</span>
        <input
          v-model="password"
          class="input"
          type="password"
          autocomplete="off"
          placeholder="输入口令"
        />
      </label>
      <p v-if="message" class="toast-line" :class="{ bad }">{{ message }}</p>
      <button class="btn primary" type="submit" :disabled="admin.busy">
        {{ admin.busy ? '验证中' : '进入后台' }}
      </button>
    </form>

    <template v-else>
      <header class="admin-head">
        <div>
          <h1>奶油研究所 · 后台</h1>
          <p>菜单版本 {{ panel.categories.length ? '已载入' : '载入中' }} · 商品 {{ panel.items.length }} 道 · 套餐 {{ panel.combos.length }} 组</p>
        </div>
        <span class="spacer"></span>
        <a class="btn" href="/">回点餐页</a>
        <button class="btn quiet" type="button" @click="logout">退出登录</button>
      </header>

      <nav class="admin-tabs">
        <button type="button" :class="{ on: tab === 'items' }" @click="tab = 'items'">商品</button>
        <button type="button" :class="{ on: tab === 'combos' }" @click="tab = 'combos'">套餐</button>
        <button type="button" :class="{ on: tab === 'stock' }" @click="tab = 'stock'">库存</button>
        <button type="button" :class="{ on: tab === 'reviews' }" @click="tab = 'reviews'">评价</button>
      </nav>

      <p v-if="message" class="toast-line" :class="{ bad }">{{ message }}</p>

      <div v-if="panel.loading" class="empty">正在读菜单和库存...</div>
      <ItemPanel v-else-if="tab === 'items'" :token="admin.token" />
      <ComboPanel v-else-if="tab === 'combos'" :token="admin.token" />
      <StockPanel v-else-if="tab === 'stock'" :token="admin.token" />
      <ReviewPanel v-else :token="admin.token" />
    </template>
  </main>
</template>
