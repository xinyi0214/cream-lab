<script setup>
/*
 * 结算层。两个状态：确认、下单成功。
 * 金额取购物车 store 里的服务端结果，下单后再取订单接口返回值，前端一次都没算过钱。
 */

import { computed, ref } from 'vue'
import { useCartStore } from '../stores/cart'
import { useOrderStore } from '../stores/order'
import { formatMoney } from '../utils/money'
import { formatSpec } from '../utils/spec'
import ReviewSheet from './ReviewSheet.vue'

const emit = defineEmits(['close'])

const cart = useCartStore()
const order = useOrderStore()

const dining = ref('自取')
const remark = ref('')
const reviewing = ref(false)
const reviewed = ref(false)

const totalText = computed(() => formatMoney(cart.total))
const subtotalText = computed(() => formatMoney(cart.subtotal))
const saveText = computed(() => formatMoney(cart.discount))
const canSubmit = computed(() => cart.count > 0 && !order.placing)

/** 套餐优惠在下单后也要能看见，订单接口把原价与优惠一起带回来了。 */
const orderSaveText = computed(() => formatMoney(order.order?.discount || 0))

async function submit() {
  if (!canSubmit.value) return
  await order.submit(dining.value, remark.value)
}

function finish() {
  order.reset()
  emit('close')
}
</script>

<template>
  <div class="mask" @click.self="emit('close')">
    <section class="sheet">
      <template v-if="!order.order">
        <header class="head">
          <h2>确认订单</h2>
          <button type="button" class="x" aria-label="关闭" @click="emit('close')">×</button>
        </header>

        <div class="block">
          <p class="label">怎么吃</p>
          <div class="seg">
            <button type="button" :class="{ on: dining === '自取' }" @click="dining = '自取'">自取</button>
            <button type="button" :class="{ on: dining === '堂食' }" @click="dining = '堂食'">堂食</button>
          </div>
        </div>

        <div class="block">
          <p class="label">想说点什么</p>
          <textarea
            v-model="remark"
            class="remark"
            rows="2"
            maxlength="60"
            placeholder="忌口、加餐具，随便写两句"
          />
        </div>

        <ul class="lines">
          <li v-for="line in cart.lines" :key="line.key">
            <div class="li-info">
              <span class="n">{{ line.name }}</span>
              <span class="sp">{{ formatSpec(line.spec) || '默认规格' }}</span>
            </div>
            <span class="q">×{{ line.qty }}</span>
            <span class="p">{{ formatMoney(line.line_total) }}</span>
          </li>
        </ul>

        <p v-if="order.error" class="err">{{ order.error }}</p>

        <footer class="foot">
          <div class="sum">
            <span v-if="cart.discount > 0" class="save">
              原价 {{ subtotalText }}，套餐省 {{ saveText }}
            </span>
            <span>合计 {{ cart.count }} 件</span>
            <strong>{{ totalText }}</strong>
          </div>
          <button type="button" class="primary" :disabled="!canSubmit" @click="submit">
            {{ order.placing ? '正在下单…' : '确认下单' }}
          </button>
        </footer>
      </template>

      <template v-else>
        <div class="done">
          <p class="stamp">已下单</p>
          <p class="no">{{ order.order.order_no }}</p>
          <p class="eta">
            {{ order.order.dining }}，大概 {{ order.order.eta_minutes }} 分钟好，
            {{ order.order.count }} 件 {{ formatMoney(order.order.total) }}
          </p>
          <p v-if="order.order.discount > 0" class="save-line">
            套餐省了 {{ orderSaveText }}
          </p>
          <p class="hint">凭单号取餐，忘掉了可以再问我</p>
        </div>
        <p v-if="reviewed" class="reviewed">谢啦，评价收到了</p>
        <button v-else type="button" class="review" @click="reviewing = true">给它打个分</button>
        <button type="button" class="primary wide" @click="finish">好</button>
      </template>
    </section>

    <ReviewSheet
      :order="reviewing ? order.order : null"
      @close="reviewing = false"
      @done="reviewing = false; reviewed = true"
    />
  </div>
</template>

<style scoped>
.mask {
  position: fixed;
  inset: 0;
  z-index: 40;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  padding-bottom: 18px;
  background: rgba(52, 44, 36, 0.18);
}

.sheet {
  width: min(680px, calc(100% - 32px));
  background: var(--card);
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: 24px 18px 24px 18px;
  padding: 18px 20px 16px;
  display: flex;
  flex-direction: column;
  gap: 14px;
  max-height: 82vh;
  overflow-y: auto;
}

.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.head h2 {
  font-family: var(--font-serif);
  font-size: 16px;
  color: var(--ink);
  font-weight: 500;
}

.x {
  font-size: 20px;
  line-height: 1;
  color: var(--ink-3);
  padding: 2px 6px;
}

.label {
  font-size: 11.5px;
  color: var(--ink-3);
  letter-spacing: 0.06em;
}

.seg {
  display: flex;
  gap: 8px;
  margin-top: 7px;
}

.seg button {
  flex: 1;
  padding: 9px 0;
  font-size: 13px;
  color: var(--ink-2);
  border: 1px solid var(--line-soft);
  border-radius: 12px 9px 12px 9px;
  background: transparent;
}

.seg button.on {
  color: var(--red);
  border-color: var(--red);
  background: rgba(163, 43, 43, 0.05);
}

.remark {
  margin-top: 7px;
  width: 100%;
  padding: 9px 11px;
  font-family: inherit;
  font-size: 13px;
  color: var(--ink);
  background: #fbf7ee;
  border: 1px dashed var(--line);
  border-radius: 12px 9px 12px 9px;
  resize: none;
  line-height: 1.6;
}

.remark::placeholder {
  color: var(--ink-3);
}

.lines {
  list-style: none;
  border-top: 1px dashed var(--line);
  padding-top: 8px;
}

.lines li {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 0;
  font-size: 12.5px;
  color: var(--ink-2);
}

.li-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.n {
  font-family: var(--font-serif);
  color: var(--ink);
}

.sp {
  font-size: 10.5px;
  color: var(--ink-3);
}

.q {
  color: var(--ink-3);
  font-size: 11.5px;
  margin-left: 4px;
}

.p {
  margin-left: auto;
  color: var(--red);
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
  gap: 14px;
  border-top: 1px dashed var(--line);
  padding-top: 12px;
}

.sum {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px 8px;
  font-size: 11.5px;
  color: var(--ink-3);
}

.sum .save {
  flex: 1 0 100%;
  font-size: 10.5px;
  color: var(--red);
}

.save-line {
  margin-top: 4px;
  font-size: 11px;
  color: var(--red);
}

.sum strong {
  font-family: var(--font-serif);
  font-size: 20px;
  font-weight: 500;
  color: var(--red);
}

.primary {
  margin-left: auto;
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

.primary.wide {
  width: 100%;
  margin-left: 0;
  padding: 12px 0;
}

.done {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 9px;
  padding: 10px 0 4px;
}

.stamp {
  display: inline-block;
  font-size: 12px;
  color: var(--blue);
  border: 1.5px solid var(--blue);
  border-radius: 999px;
  padding: 3px 12px;
  transform: rotate(-3deg);
  letter-spacing: 0.12em;
}

.no {
  font-family: var(--font-serif);
  font-size: 26px;
  letter-spacing: 0.06em;
  color: var(--ink);
  margin-top: 2px;
}

.eta {
  font-size: 12.5px;
  color: var(--ink-2);
  text-align: center;
  line-height: 1.7;
}

.hint {
  font-size: 11px;
  color: var(--ink-3);
}

.review {
  width: 100%;
  padding: 9px 0;
  font-size: 12.5px;
  color: var(--red);
  border: 1px solid var(--red);
  border-radius: 14px;
  background: transparent;
  letter-spacing: 0.06em;
}

.review:hover {
  background: rgba(163, 43, 43, 0.05);
}

.reviewed {
  font-size: 12px;
  color: var(--ink-3);
  padding: 4px 0;
}
</style>
