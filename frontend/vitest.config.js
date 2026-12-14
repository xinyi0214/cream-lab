import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vitest/config'

/*
 * 前端两套测试共用一份配置：
 * - 逻辑测试跑在 node 里，只盖工具函数与 store，快
 * - 组件渲染测试在文件头写 `// @vitest-environment jsdom` 单独切环境，
 *   不把全局环境改成 jsdom，免得逻辑测试平白变慢
 *
 * 要编译 .vue 就必须加载 vue 插件，这是从「只测逻辑」走到「也测组件」时
 * 唯一躲不开的改动。为什么改口径见 docs/10-开发过程与取舍.md 第 32 节。
 */
export default defineConfig({
  plugins: [vue()],
  test: {
    environment: 'node',
    include: ['src/**/*.spec.js'],
    restoreMocks: true
  }
})
