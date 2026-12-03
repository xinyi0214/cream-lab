<script setup>
import { computed, onMounted, ref } from 'vue'

const info = ref(null)
const loading = ref(true)
const error = ref('')

const online = computed(() => Boolean(info.value))

async function check() {
  loading.value = true
  error.value = ''
  try {
    const resp = await fetch('/api/health')
    const body = await resp.json()
    if (body.code === 0) {
      info.value = body.data
    } else {
      throw new Error(body.message || '接口返回异常')
    }
  } catch (err) {
    info.value = null
    error.value = err.message || '连接失败'
  } finally {
    loading.value = false
  }
}

onMounted(check)
</script>

<template>
  <div class="page">
    <header class="brand">
      <h1>奶油研究所</h1>
      <p class="sub">Cake · Dessert · Coffee</p>
    </header>

    <main class="card">
      <div class="scene">
        <svg class="mascot" viewBox="0 0 200 160" role="img" aria-label="店员小动物">
          <g fill="none" stroke="#A32B2B" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <circle cx="66" cy="34" r="15" fill="#FFFDFA" />
            <circle cx="134" cy="34" r="15" fill="#FFFDFA" />
            <circle cx="100" cy="68" r="42" fill="#FFFDFA" />
            <ellipse cx="74" cy="80" rx="9" ry="5" fill="rgba(163,43,43,0.13)" stroke="none" />
            <ellipse cx="126" cy="80" rx="9" ry="5" fill="rgba(163,43,43,0.13)" stroke="none" />
            <circle cx="84" cy="64" r="3.6" fill="#A32B2B" stroke="none" />
            <circle cx="116" cy="64" r="3.6" fill="#A32B2B" stroke="none" />
            <path d="M94 76 q6 7 12 0" />
            <path d="M8 128 H192" stroke-width="2.6" />
            <rect x="26" y="109" width="34" height="19" rx="5" fill="#FFFDFA" />
            <path d="M26 117 q8.5 -7 17 0 q8.5 7 17 0" />
            <circle cx="43" cy="105" r="3.6" fill="#A32B2B" stroke="none" />
            <rect x="140" y="109" width="26" height="19" rx="4" fill="#FFFDFA" />
            <path d="M166 113 q9 1 9 8 q0 7 -9 6" />
          </g>
        </svg>
        <p class="bubble">欢迎光临<br />想吃点什么？</p>
      </div>

      <div class="status" :class="{ ok: online, bad: !online && !loading }">
        <span class="dot"></span>
        <span class="text">
          <template v-if="loading">正在连接后端…</template>
          <template v-else-if="online">后端在线 · {{ info.module }} · v{{ info.version }}</template>
          <template v-else>后端未连接</template>
        </span>
        <button class="retry" :disabled="loading" @click="check">重试</button>
      </div>

      <p v-if="online" class="hint">骨架已通，服务器时间 {{ info.server_time }}。下一步做菜单页。</p>
      <p v-else-if="!loading" class="hint err">
        在 backend 目录执行 uvicorn app.main:app --reload --port 8000，再点重试。{{ error }}
      </p>
    </main>

    <footer class="foot">M0 · 工程骨架</footer>
  </div>
</template>

<style scoped>
.page {
  min-height: 100%;
  max-width: 560px;
  margin: 0 auto;
  padding: 48px 20px 40px;
  display: flex;
  flex-direction: column;
  gap: 22px;
}

.brand {
  text-align: center;
}

.brand h1 {
  font-size: 26px;
  color: var(--red);
  letter-spacing: 0.12em;
}

.brand .sub {
  margin-top: 6px;
  font-family: var(--font-serif);
  font-size: 11.5px;
  letter-spacing: 0.32em;
  color: var(--ink-3);
  text-transform: uppercase;
}

.card {
  background: var(--card);
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: 30px 20px 30px 20px;
  padding: 28px 26px 26px;
}

.scene {
  display: flex;
  align-items: center;
  gap: 10px;
  padding-bottom: 18px;
}

.mascot {
  width: 190px;
  flex: 0 0 190px;
}

.bubble {
  position: relative;
  font-size: 13px;
  line-height: 1.75;
  color: var(--red);
  padding: 10px 16px;
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: 20px 20px 20px 6px;
  background: var(--card);
  transform: rotate(-1.2deg);
}

.status {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 14px;
  border-radius: var(--radius-md);
  background: var(--paper);
  font-size: 12.5px;
  color: var(--ink-2);
}

.status .dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--ink-3);
  flex: 0 0 8px;
}

.status.ok .dot {
  background: #5f8a56;
}

.status.bad .dot {
  background: var(--red);
}

.status.ok {
  background: rgba(168, 200, 220, 0.34);
  color: #2a3d47;
}

.status .text {
  flex: 1;
}

.retry {
  font-size: 12px;
  color: var(--red);
  border-bottom: 1px dashed var(--line-soft);
  padding-bottom: 1px;
}

.retry:disabled {
  color: var(--ink-3);
  cursor: default;
}

.hint {
  margin-top: 12px;
  font-size: 12px;
  color: var(--ink-3);
  line-height: 1.7;
}

.hint.err {
  color: #9a5a3c;
}

.foot {
  text-align: center;
  font-family: var(--font-serif);
  font-size: 11px;
  letter-spacing: 0.24em;
  color: var(--ink-3);
}
</style>
