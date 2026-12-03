<script setup>
/*
 * 店内吉祥物。线稿单色，只允许主红与卡白两个色，见 ADR-0006。
 * variant: chiikawa 小白团子 | bear 圆头小熊
 */
defineProps({
  variant: { type: String, default: 'chiikawa' }
})
</script>

<template>
  <svg class="mascot" viewBox="0 0 200 160" role="img" aria-label="店员小动物">
    <!-- 小白团子 -->
    <g
      v-if="variant === 'chiikawa'"
      fill="none"
      stroke="#A32B2B"
      stroke-width="2.2"
      stroke-linecap="round"
      stroke-linejoin="round"
    >
      <!-- 耳朵，先画，底部被头部盖住 -->
      <path d="M80 41 C78 30 88 27 91 37" fill="#FFFDFA" />
      <path d="M120 41 C122 30 112 27 109 37" fill="#FFFDFA" />
      <!-- 身体与手 -->
      <rect x="78" y="94" width="44" height="42" rx="15" fill="#FFFDFA" />
      <path d="M78 107 q-10 5 -9 13" />
      <path d="M122 107 q10 5 9 13" />
      <!-- 头 -->
      <ellipse cx="100" cy="69" rx="37" ry="34" fill="#FFFDFA" />
      <!-- 眼睛与嘴 -->
      <ellipse cx="86" cy="67" rx="3.1" ry="3.5" fill="#A32B2B" stroke="none" />
      <ellipse cx="114" cy="67" rx="3.1" ry="3.5" fill="#A32B2B" stroke="none" />
      <path d="M96.5 78 q3.5 4.4 7 0" />
      <!-- 柜台 -->
      <path d="M14 134 H186" stroke-width="2.6" />
      <!-- 左边蛋糕 -->
      <rect x="22" y="116" width="34" height="18" rx="5" fill="#FFFDFA" />
      <path d="M22 123 q8.5 -6 17 0 q8.5 6 17 0" />
      <circle cx="39" cy="112" r="3.6" fill="#A32B2B" stroke="none" />
      <!-- 右边杯子 -->
      <rect x="148" y="116" width="22" height="18" rx="4" fill="#FFFDFA" />
      <path d="M170 120 q8 1 8 6 q0 6 -8 6" />
    </g>

    <!-- 圆头小熊 -->
    <g
      v-else
      fill="none"
      stroke="#A32B2B"
      stroke-width="2.2"
      stroke-linecap="round"
      stroke-linejoin="round"
    >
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
</template>

<style scoped>
.mascot {
  width: 190px;
  flex: 0 0 190px;
}
</style>
