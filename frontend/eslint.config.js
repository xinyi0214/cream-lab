import js from '@eslint/js'
import pluginVue from 'eslint-plugin-vue'
import globals from 'globals'

/*
 * 前端静态检查。CI 里排在 vitest 前面，语法与未定义名这类问题在这里就断。
 *
 * 只引 js 推荐集加 vue 的 essential，不引 vue 的 recommended：
 * recommended 里大半是属性顺序、缩进、每行几个 attribute 这类格式规则，
 * 与手写的手账风模板打架，跑一遍会刷出上百条纯格式问题，改完 diff 全是空白变化。
 * 要格式统一该上 Prettier，那是另一件事，这里只管会不会出错。
 */
export default [
  {
    // dist 是构建产物，public 里的东西不经打包
    ignores: ['dist/**', 'node_modules/**', 'public/**'],
  },
  js.configs.recommended,
  ...pluginVue.configs['flat/essential'],
  {
    files: ['**/*.{js,vue}'],
    languageOptions: {
      ecmaVersion: 'latest',
      sourceType: 'module',
      globals: {
        ...globals.browser,
      },
    },
    rules: {
      // 下划线开头的是故意不用的：解构里丢掉不关心的字段时常见
      'no-unused-vars': ['error', { argsIgnorePattern: '^_', varsIgnorePattern: '^_' }],
      // console 在调试里有用，正式代码里也不至于成灾，不设门
      'no-console': 'off',
    },
  },
  {
    // 构建配置跑在 Node 里，有 process、__dirname
    files: ['*.config.js'],
    languageOptions: {
      globals: {
        ...globals.node,
      },
    },
  },
]
