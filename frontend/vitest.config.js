import { defineConfig } from 'vitest/config'

/*
 * 前端单测只盖逻辑层：工具函数与两个 store 的行为，不测组件渲染。
 * 环境用 node，不引 jsdom，所以这里不加载 vue 插件。
 * 理由见 docs/10-开发过程与取舍.md 第 11 节：能断言的只有行为，
 * 颜色间距这类靠截图核对更有效。
 */
export default defineConfig({
  test: {
    environment: 'node',
    include: ['src/**/*.spec.js'],
    restoreMocks: true
  }
})
