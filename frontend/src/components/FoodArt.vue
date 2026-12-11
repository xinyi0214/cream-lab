<script setup>
/* 分类线稿图标。全部 currentColor 单色描边，不加填充色块。 */
defineProps({
  name: { type: String, default: 'cake' }
})
</script>

<template>
  <svg class="art" viewBox="0 0 120 120" fill="none" stroke="currentColor" stroke-width="2.2"
       stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <!-- 切件蛋糕 -->
    <g v-if="name === 'cake'">
      <path d="M32 92 V52 h60 v40" />
      <path d="M32 52 q7.5 -13 15 0 q7.5 -13 15 0 q7.5 -13 15 0 q7.5 -13 15 0" />
      <path d="M32 68 h60" />
      <path d="M32 80 h60" />
      <circle cx="62" cy="36" r="4.5" />
      <path d="M62 31 q5 -6 10 -6" />
    </g>

    <!-- 挞派 -->
    <g v-else-if="name === 'tart'">
      <path d="M24 66 q0 -16 36 -16 q36 0 36 16 v4 q0 16 -36 16 q-36 0 -36 -16 z" />
      <ellipse cx="60" cy="64" rx="36" ry="13" />
      <path d="M42 78 q4 4 8 0 q4 4 8 0 q4 4 8 0" />
      <circle cx="60" cy="60" r="4" />
    </g>

    <!-- 冰淇淋 -->
    <g v-else-if="name === 'ice'">
      <path d="M46 62 L60 104 L74 62" />
      <path d="M46 70 q-6 -6 0 -10" />
      <circle cx="60" cy="46" r="17" />
      <path d="M50 38 q10 -10 20 0" />
      <path d="M60 29 V20" />
    </g>

    <!-- 慕斯 -->
    <g v-else-if="name === 'mousse'">
      <path d="M38 54 h44 l-6 42 q-1 6 -7 6 h-18 q-6 0 -7 -6 z" />
      <path d="M38 54 q0 -13 22 -13 q22 0 22 13" />
      <path d="M50 47 q10 -10 20 0" />
      <circle cx="60" cy="30" r="4" />
      <path d="M44 70 h32" />
    </g>

    <!-- 饮品 -->
    <g v-else-if="name === 'drink'">
      <path d="M36 50 h48 l-7 46 q-1 6 -7 6 h-20 q-6 0 -7 -6 z" />
      <path d="M32 50 h56" />
      <path d="M70 50 L80 20" />
      <path d="M48 64 q12 6 24 0" />
    </g>

    <!-- 烘焙可颂 -->
    <g v-else-if="name === 'bake'">
      <path d="M26 76 q0 -30 34 -30 q34 0 34 30 q0 6 -6 6 h-56 q-6 0 -6 -6 z" />
      <path d="M42 68 l12 -12" />
      <path d="M58 68 l12 -12" />
      <path d="M74 68 l10 -10" />
    </g>

    <!-- 布丁 -->
    <g v-else-if="name === 'pudding'">
      <path d="M34 58 h52 l-9 32 q-2 6 -8 6 h-18 q-6 0 -8 -6 z" />
      <path d="M34 58 q0 -12 26 -12 q26 0 26 12" />
      <path d="M41 71 h38" />
    </g>

    <!-- 咸点三明治 -->
    <g v-else-if="name === 'savory'">
      <path d="M20 78 L60 34 L100 78 Z" />
      <path d="M32 68 q9 6 18 0 q9 6 18 0" />
    </g>

    <!-- 果茶气泡 -->
    <g v-else-if="name === 'tea'">
      <path d="M38 46 h44 l-7 46 q-1 6 -6 6 h-18 q-5 0 -6 -6 z" />
      <path d="M34 46 h52" />
      <circle cx="68" cy="64" r="9" />
      <path d="M68 55 v18 M59 64 h18" />
      <path d="M78 42 L86 20" />
    </g>

    <!-- 饼干 -->
    <g v-else-if="name === 'cookie'">
      <circle cx="60" cy="64" r="27" />
      <circle cx="49" cy="56" r="3.2" />
      <circle cx="69" cy="59" r="3.2" />
      <circle cx="57" cy="75" r="3.2" />
      <circle cx="73" cy="73" r="2.6" />
    </g>

    <!-- 儿童款 -->
    <g v-else-if="name === 'kids'">
      <circle cx="60" cy="68" r="24" />
      <circle cx="39" cy="47" r="10" />
      <circle cx="81" cy="47" r="10" />
      <circle cx="51" cy="63" r="2.8" />
      <circle cx="69" cy="63" r="2.8" />
      <ellipse cx="60" cy="77" rx="9" ry="7" />
      <circle cx="60" cy="73" r="2.6" />
    </g>

    <!-- 整模蛋糕 -->
    <g v-else>
      <path d="M28 92 V64 q0 -18 32 -18 q32 0 32 18 v28" />
      <path d="M22 92 h76" />
      <path d="M32 70 h56" />
      <path d="M48 46 V34" />
      <path d="M60 46 V30" />
      <path d="M72 46 V34" />
      <path d="M48 34 q0 -6 0 -6" />
      <circle cx="48" cy="28" r="2.5" />
      <circle cx="60" cy="24" r="2.5" />
      <circle cx="72" cy="28" r="2.5" />
    </g>
  </svg>
</template>

<style scoped>
.art {
  width: 100%;
  height: 100%;
  color: var(--red);
}
</style>
