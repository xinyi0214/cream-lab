<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useChatStore } from '../stores/chat'
import { useCartStore } from '../stores/cart'
import { useMenuStore } from '../stores/menu'
import { formatSpec } from '../utils/spec'
import ShopMascot from '../components/ShopMascot.vue'
import PlanCard from '../components/PlanCard.vue'

const chat = useChatStore()
const cart = useCartStore()
const menu = useMenuStore()

const draft = ref('')
const listEl = ref(null)

const quick = [
  '来一份提拉米苏',
  '一杯大杯燕麦奶半糖拿铁',
  '三个人，一百块以内，不太甜',
  '都删了吧'
]

const showQuick = computed(() => chat.messages.length === 0)

function nameOf(itemId) {
  const hit = menu.items.find((item) => item.id === itemId)
  return hit ? hit.name : itemId
}

function actionLabel(action) {
  if (action.type === 'add_item') {
    const spec = formatSpec(action.spec)
    return `加购 ${nameOf(action.item_id)}${spec ? ' · ' + spec : ''} × ${action.qty || 1}`
  }
  if (action.type === 'set_qty') {
    return `改量 ${nameOf((action.key || action.item_id || '').split('|')[0])} × ${action.qty}`
  }
  if (action.type === 'remove_item') {
    return `删除 ${nameOf((action.key || action.item_id || '').split('|')[0])}`
  }
  if (action.type === 'clear_cart') return '清空购物车'
  if (action.type === 'checkout') return '去结算'
  return action.type
}

async function submit(text) {
  const content = (text ?? draft.value).trim()
  if (!content || chat.pending) return
  draft.value = ''
  await chat.send(content)
}

function scrollToEnd() {
  nextTick(() => {
    if (listEl.value) listEl.value.scrollTop = listEl.value.scrollHeight
  })
}

watch(() => [chat.messages.length, chat.pending], scrollToEnd)

onMounted(() => {
  if (!menu.items.length) menu.load()
})
</script>

<template>
  <section class="chat">
    <div ref="listEl" class="list">
      <div v-if="showQuick" class="hello">
        <div class="hello-art"><ShopMascot /></div>
        <p class="hello-title">直接跟我说想吃什么</p>
        <p class="hello-body">
          菜名、份量、甜度加料都能一句话说完。说错了也行，让我改就行。
        </p>
      </div>

      <div
        v-for="message in chat.messages"
        :key="message.id"
        class="row"
        :class="message.role"
      >
        <div v-if="message.role === 'assistant'" class="avatar">
          <!-- 30px 放不下整幅场景，这里只画头，跟主角色的语言保持一致 -->
          <svg viewBox="0 0 40 40" aria-hidden="true">
            <g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M8 16 C6 8 13 7 15 13" fill="var(--card)" />
              <path d="M32 16 C34 8 27 7 25 13" fill="var(--card)" />
              <ellipse cx="20" cy="22" rx="13" ry="12" fill="var(--card)" />
              <circle cx="15.5" cy="21" r="1.7" fill="currentColor" stroke="none" />
              <circle cx="24.5" cy="21" r="1.7" fill="currentColor" stroke="none" />
              <path d="M18.5 25.2 q1.5 1.7 3 0" />
            </g>
          </svg>
        </div>

        <div class="body" :class="{ wide: message.plan }">
          <p v-if="message.pending" class="typing"><span /><span /><span /></p>

          <template v-else>
            <div class="bubble" :class="{ error: message.error }">
              <p>{{ message.text }}</p>
            </div>

            <!-- 配餐这一轮，卡片已经把清单和金额说清楚了，不再重复动作条与摘要 -->
            <PlanCard v-if="message.plan" :plan="message.plan" :spoken="message.text" />

            <ul v-if="message.actions && message.actions.length && !message.plan" class="acts">
              <li v-for="(action, index) in message.actions" :key="index">{{ actionLabel(action) }}</li>
            </ul>

            <p v-if="message.summary && !message.plan" class="summary">{{ message.summary }}</p>

            <p v-if="message.degraded" class="degraded">
              网络不稳，这句是按本地规则办的
            </p>
          </template>
        </div>
      </div>
    </div>

    <div v-if="showQuick" class="chips">
      <button v-for="text in quick" :key="text" type="button" class="chip" @click="submit(text)">
        {{ text }}
      </button>
    </div>

    <form class="composer" @submit.prevent="submit()">
      <input
        v-model="draft"
        type="text"
        :placeholder="chat.pending ? '小奶油在想…' : '比如：两个蛋挞，一杯冰拿铁'"
        :disabled="chat.pending"
        maxlength="120"
      />
      <button type="submit" class="send" :disabled="chat.pending || !draft.trim()">发送</button>
    </form>

    <p class="hint">
      当前购物车 {{ cart.count }} 件，合计 ¥{{ cart.total.toFixed(2) }}
    </p>
  </section>
</template>

<style scoped>
.chat {
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: var(--radius-lg) var(--radius-md) var(--radius-lg) var(--radius-md);
  background: var(--card);
  padding: 18px 18px 14px;
  margin-bottom: 110px;
}

.list {
  max-height: 52vh;
  min-height: 220px;
  overflow-y: auto;
  padding-right: 4px;
  scrollbar-width: thin;
}

.hello {
  text-align: center;
  padding: 18px 10px 6px;
}

.hello-art {
  width: 96px;
  margin: 0 auto 10px;
}

.hello-title {
  font-family: var(--font-serif);
  font-size: 16px;
  color: var(--red);
}

.hello-body {
  margin-top: 6px;
  font-size: 12px;
  line-height: 1.85;
  color: var(--ink-3);
}

.row {
  display: flex;
  gap: 8px;
  margin-bottom: 16px;
  align-items: flex-start;
}

.row.user {
  justify-content: flex-end;
}

.avatar {
  width: 30px;
  height: 30px;
  flex: 0 0 30px;
  margin-top: 2px;
  color: var(--red);
}

.avatar svg {
  width: 100%;
  height: 100%;
  display: block;
}

.body {
  max-width: min(78%, 460px);
}

/* 配餐卡内容比一句话多，气泡宽度放一点，卡片才不挤 */
.body.wide {
  max-width: min(88%, 520px);
}

.row.user .body {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
}

.bubble {
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: 16px 16px 16px 4px;
  background: var(--paper);
  padding: 10px 14px;
  font-size: 13px;
  line-height: 1.8;
  color: var(--ink);
}

.row.user .bubble {
  background: var(--red);
  color: var(--card);
  border-color: var(--red);
  border-radius: 16px 16px 4px 16px;
}

.bubble.error {
  border-style: dashed;
  border-color: var(--red);
  background: var(--red-soft);
  color: var(--red-ink);
}

.acts {
  list-style: none;
  margin: 6px 0 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.acts li {
  font-size: 10.5px;
  color: var(--red);
  border: 1px dashed var(--line-soft);
  border-radius: 999px;
  padding: 2px 9px;
  letter-spacing: 0.02em;
}

.summary {
  margin-top: 6px;
  font-size: 11.5px;
  color: var(--ink-2);
  letter-spacing: 0.02em;
}

.degraded {
  margin-top: 6px;
  font-size: 10.5px;
  color: var(--blue-deep);
}

.typing {
  display: flex;
  gap: 4px;
  padding: 12px 14px;
  border: var(--stroke-thin) dashed var(--line-soft);
  border-radius: 16px 16px 16px 4px;
}

.typing span {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--red);
  opacity: 0.35;
  animation: blink 1.1s ease-in-out infinite;
}

.typing span:nth-child(2) { animation-delay: 0.18s; }
.typing span:nth-child(3) { animation-delay: 0.36s; }

@keyframes blink {
  0%, 100% { opacity: 0.25; transform: translateY(0); }
  50% { opacity: 1; transform: translateY(-2px); }
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  padding: 10px 0 4px;
  border-top: 1px dashed var(--line);
  margin-top: 8px;
}

.chip {
  font-size: 11.5px;
  color: var(--red);
  background: var(--paper);
  border: var(--stroke-thin) solid transparent;
  border-radius: 999px;
  padding: 6px 13px;
  transition: all 0.16s ease;
}

.chip:hover {
  border-color: var(--line-soft);
  transform: rotate(-0.8deg);
}

.composer {
  display: flex;
  gap: 8px;
  padding-top: 10px;
  border-top: 1px dashed var(--line);
}

.composer input {
  flex: 1;
  font-family: inherit;
  font-size: 13px;
  color: var(--ink);
  background: var(--paper);
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: var(--radius-md);
  padding: 10px 14px;
  outline: none;
}

.composer input:focus {
  border-color: var(--red);
}

.composer input::placeholder {
  color: var(--ink-3);
}

.send {
  flex: 0 0 auto;
  font-size: 13px;
  color: var(--card);
  background: var(--red);
  border-radius: var(--radius-md) var(--radius-lg) var(--radius-md) var(--radius-lg);
  padding: 0 22px;
  transition: background 0.16s ease;
}

.send:hover:not(:disabled) {
  background: var(--red-ink);
}

.send:disabled {
  background: var(--line);
  cursor: not-allowed;
}

.hint {
  margin-top: 8px;
  text-align: center;
  font-size: 10.5px;
  letter-spacing: 0.1em;
  color: var(--ink-3);
}

@media (max-width: 560px) {
  .chat {
    padding: 14px 12px 12px;
  }

  .list {
    max-height: 54vh;
  }

  .body {
    max-width: 84%;
  }
}
</style>
