<script setup>
import Mascot from './components/Mascot.vue'
import MenuView from './views/MenuView.vue'
import CartBar from './components/CartBar.vue'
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
      <p class="bubble">想吃点什么？<br />点加号自己选，或者等会儿直接跟我说。</p>
    </header>

    <MenuView />
    <CartBar />

    <footer class="foot">M1 · 菜单与手动加购</footer>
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
  padding-bottom: 24px;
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
}
</style>
