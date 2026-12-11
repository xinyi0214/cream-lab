<script setup>
import { computed, ref } from 'vue'
import { useCartStore } from '../stores/cart'
import { formatSpec } from '../utils/spec'
import { formatMoney } from '../utils/money'
import CheckoutSheet from './CheckoutSheet.vue'

const cart = useCartStore()
const open = ref(false)
const checkoutOpen = ref(false)

const totalText = computed(() => formatMoney(cart.total))
const subtotalText = computed(() => formatMoney(cart.subtotal))
const saveText = computed(() => formatMoney(cart.discount))
const visible = computed(() => cart.count > 0 || open.value)

/** 套餐展开出来的行，在明细里标一下，顾客才知道哪几样是一套的。 */
function comboName(line) {
  return line.combo_id ? '套餐' : ''
}

/** 打开结算时先收起购物车面板，两层不叠。 */
function openCheckout() {
  open.value = false
  checkoutOpen.value = true
}
</script>

<template>
  <div v-if="visible" class="wrap">
    <transition name="panel">
      <section v-if="open" class="panel">
        <header class="head">
          <span>购物车 · {{ cart.count }} 件</span>
          <button type="button" class="clear" :disabled="cart.pending" @click="cart.clear()">清空</button>
        </header>

        <ul class="lines">
          <li v-for="line in cart.lines" :key="line.key" class="line">
            <div class="info">
              <p class="name">
                {{ line.name }}
                <span v-if="comboName(line)" class="combo-tag">套餐</span>
              </p>
              <p class="spec">{{ formatSpec(line.spec) || '默认规格' }}</p>
            </div>
            <div class="qty">
              <button type="button" aria-label="减少" :disabled="cart.pending" @click="cart.setQty(line.key, line.qty - 1)">−</button>
              <span>{{ line.qty }}</span>
              <button type="button" aria-label="增加" :disabled="cart.pending" @click="cart.setQty(line.key, line.qty + 1)">+</button>
            </div>
            <span class="line-price">{{ formatMoney(line.line_total) }}</span>
          </li>
        </ul>

        <p v-if="cart.discount > 0" class="save-line">
          原价 {{ subtotalText }}，套餐省 {{ saveText }}
        </p>
      </section>
    </transition>

    <div class="bar">
      <button type="button" class="summary" @click="open = !open">
        <span class="badge">{{ cart.count }}</span>
        <span class="label">{{ open ? '收起' : '查看' }}</span>
      </button>
      <span class="total">
        <em v-if="cart.discount > 0">已省 {{ saveText }}</em>
        {{ totalText }}
      </span>
      <button type="button" class="checkout" :disabled="cart.count === 0 || cart.pending" @click="openCheckout">
        去结算
      </button>
    </div>
  </div>

  <CheckoutSheet v-if="checkoutOpen" @close="checkoutOpen = false" />
</template>

<style scoped>
.wrap {
  position: fixed;
  left: 50%;
  bottom: 18px;
  transform: translateX(-50%);
  width: min(680px, calc(100% - 32px));
  z-index: 30;
}

.panel {
  background: var(--card);
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: 24px 18px 24px 18px;
  padding: 16px 18px 12px;
  margin-bottom: 10px;
  max-height: 46vh;
  overflow-y: auto;
}

.head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12.5px;
  color: var(--ink);
  padding-bottom: 10px;
  border-bottom: 1px dashed var(--line);
}

.clear {
  font-size: 11.5px;
  color: var(--ink-3);
}

.lines {
  list-style: none;
}

.line {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 11px 0;
  border-bottom: 1px dashed rgba(201, 192, 180, 0.55);
}

.info {
  flex: 1;
  min-width: 0;
}

.name {
  font-family: var(--font-serif);
  font-size: 13.5px;
  color: var(--ink);
  display: flex;
  align-items: center;
  gap: 6px;
}

.combo-tag {
  font-family: var(--font-sans, inherit);
  font-size: 9.5px;
  color: var(--red);
  border: 1px solid rgba(163, 43, 43, 0.35);
  border-radius: 6px;
  padding: 0 4px;
  line-height: 1.5;
  letter-spacing: 0.04em;
}

.save-line {
  margin-top: 10px;
  padding-top: 9px;
  border-top: 1px dashed var(--line);
  font-size: 11px;
  color: var(--ink-3);
  text-align: right;
}

.spec {
  margin-top: 3px;
  font-size: 11px;
  color: var(--ink-3);
}

.qty {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
  color: var(--ink);
}

.qty button {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  border: 1px solid var(--line-soft);
  color: var(--red);
  font-size: 13px;
  line-height: 1;
}

.line-price {
  width: 56px;
  text-align: right;
  font-family: var(--font-serif);
  font-size: 13.5px;
  color: var(--red);
}

.bar {
  display: flex;
  align-items: center;
  gap: 14px;
  background: var(--card);
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: 20px 14px 20px 14px;
  padding: 10px 12px 10px 14px;
}

.summary {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 12.5px;
  color: var(--ink-2);
}

.badge {
  min-width: 22px;
  height: 22px;
  padding: 0 6px;
  border-radius: 11px;
  background: var(--red);
  color: var(--card);
  font-size: 11.5px;
  display: grid;
  place-items: center;
}

.label {
  letter-spacing: 0.04em;
}

.total {
  margin-left: auto;
  font-family: var(--font-serif);
  font-size: 18px;
  color: var(--red);
  display: flex;
  align-items: baseline;
  gap: 7px;
}

.total em {
  font-style: normal;
  font-size: 10.5px;
  color: var(--ink-3);
}

.checkout {
  background: var(--red);
  color: var(--card);
  border-radius: 14px;
  padding: 9px 18px;
  font-size: 13px;
  letter-spacing: 0.06em;
}

.checkout:disabled {
  background: var(--line);
  cursor: not-allowed;
}

.panel-enter-active,
.panel-leave-active {
  transition: opacity 0.16s ease, transform 0.16s ease;
}

.panel-enter-from,
.panel-leave-to {
  opacity: 0;
  transform: translateY(6px);
}
</style>
