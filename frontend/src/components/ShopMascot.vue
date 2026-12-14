<script setup>
/*
 * 店员小奶油。图由 tools/cutout_mascot.py 从顾客给的图抠底生成，
 * 保留原作用色，只去掉白底，见 ADR-0010。
 */
import mascotUrl from '../assets/mascot.png'
</script>

<template>
  <img class="mascot" :src="mascotUrl" alt="店员小奶油" />
</template>

<style scoped>
.mascot {
  width: 100%;
  display: block;
}
</style>
