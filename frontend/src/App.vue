<script setup>
import { ref } from 'vue'
import Mascot from './components/Mascot.vue'
import MenuView from './views/MenuView.vue'
import ChatView from './views/ChatView.vue'
import CartBar from './components/CartBar.vue'

const tab = ref('menu')
</script>

<template>
  <div class="page">
    <header class="top">
      <div class="mascot">
        <Mascot variant="chiikawa" />
      </div>
      <div class="title">
        <h1>奶油研究所</h1>
        <p class="sub">CAKE · DESSERT · COFFEE</p>
      </div>
      <p class="bubble">想吃点什么？<br />自己点，或者直接跟我说。</p>
    </header>

    <nav class="switch">
      <button type="button" :class="{ on: tab === 'menu' }" @click="tab = 'menu'">看菜单</button>
      <button type="button" :class="{ on: tab === 'chat' }" @click="tab = 'chat'">跟小奶油说</button>
    </nav>

    <MenuView v-show="tab === 'menu'" />
    <ChatView v-show="tab === 'chat'" />
    <CartBar />

    <footer class="foot">M3 · 一句话点单</footer>
  </div>
</template>

<style scoped>
.page {
  max-width: 1000px;
  margin: 0 auto;
  padding: 34px 22px 30px;
}

.top {
  display: flex;
  align-items: flex-end;
  gap: 14px;
  padding-bottom: 18px;
  flex-wrap: wrap;
}

.mascot {
  width: 96px;
  flex: 0 0 96px;
}

.title {
  padding-bottom: 4px;
}

.title h1 {
  font-size: 27px;
  color: var(--red);
  letter-spacing: 0.14em;
}

.sub {
  margin-top: 5px;
  font-size: 10.5px;
  letter-spacing: 0.3em;
  color: var(--ink-3);
}

.bubble {
  margin-left: auto;
  align-self: center;
  font-size: 11.5px;
  line-height: 1.8;
  color: var(--red);
  padding: 9px 14px;
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: 18px 18px 18px 4px;
  background: var(--card);
  transform: rotate(-1deg);
  max-width: 240px;
}

.switch {
  display: inline-flex;
  gap: 4px;
  padding: 5px;
  margin-bottom: 16px;
  border: var(--stroke-thin) solid var(--line-soft);
  border-radius: 999px;
  background: var(--card);
}

.switch button {
  font-size: 12.5px;
  letter-spacing: 0.06em;
  color: var(--ink-2);
  padding: 7px 20px;
  border-radius: 999px;
  transition: all 0.16s ease;
}

.switch button:hover {
  color: var(--red);
}

.switch button.on {
  color: var(--card);
  background: var(--red);
  transform: rotate(-1deg);
}

.foot {
  margin-top: 26px;
  text-align: center;
  font-family: var(--font-serif);
  font-size: 11px;
  letter-spacing: 0.24em;
  color: var(--ink-3);
}

@media (max-width: 560px) {
  .bubble {
    margin-left: 0;
    max-width: none;
    width: 100%;
  }

  .switch {
    display: flex;
  }

  .switch button {
    flex: 1;
  }
}
</style>
