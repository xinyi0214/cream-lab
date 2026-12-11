import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../api/client', () => ({
  executeCart: vi.fn(),
  fetchMenu: vi.fn(),
  sendChat: vi.fn(),
  placeOrder: vi.fn()
}))

import { executeCart } from '../api/client'
import { useCartStore } from './cart'

const LINE_A = {
  key: 'c01|addon:|sweet:标准',
  item_id: 'c01',
  name: '提拉米苏',
  unit: '份',
  qty: 1,
  unit_price: 32,
  line_total: 32,
  spec: { sweet: ['标准'], addon: [] }
}

/** 照后端 /api/cart 的返回结构造一个响应。 */
function reply(lines, { rejected = [], warnings = [] } = {}) {
  return {
    cart: lines,
    totals: {
      count: lines.reduce((n, line) => n + line.qty, 0),
      total: lines.reduce((n, line) => n + line.line_total, 0)
    },
    rejected,
    warnings
  }
}

beforeEach(() => {
  setActivePinia(createPinia())
})

/** apply 把请求排在 queue.then 里，是微任务。断言发起次数前要先让位。 */
const flush = () => new Promise((resolve) => setTimeout(resolve, 0))

describe('加购与接管', () => {
  it('服务端返回什么就存什么，前端不做加减', async () => {
    executeCart.mockResolvedValue(reply([LINE_A]))
    const store = useCartStore()

    await store.add({ id: 'c01' }, { sweet: ['标准'], addon: [] })

    expect(store.lines).toEqual([LINE_A])
    expect(store.count).toBe(1)
    expect(store.total).toBe(32)
    expect(store.isEmpty).toBe(false)
  })

  it('发给服务端的购物车只有商品、数量、规格，一个价格字段都不带', async () => {
    executeCart.mockResolvedValue(reply([LINE_A]))
    const store = useCartStore()

    await store.add({ id: 'c01' }, { sweet: ['标准'], addon: [] }, 2)

    const [payload, actions] = executeCart.mock.calls[0]
    expect(payload).toEqual([]) // 首次加购时车是空的
    expect(actions).toEqual([
      { type: 'add_item', item_id: 'c01', spec: { sweet: ['标准'], addon: [] }, qty: 2 }
    ])
  })

  it('车里已有东西时，payload 只保留三个字段', async () => {
    executeCart.mockResolvedValue(reply([LINE_A]))
    const store = useCartStore()

    await store.add({ id: 'c01' }, {}, 1)
    await store.setQty(LINE_A.key, 3)

    const [payload] = executeCart.mock.calls[1]
    expect(payload).toEqual([
      { item_id: 'c01', qty: 1, spec: { sweet: ['标准'], addon: [] } }
    ])
  })
})

describe('串行队列', () => {
  it('前一笔没回来，后一笔不发出去', async () => {
    let releaseFirst
    executeCart.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          releaseFirst = resolve
        })
    )

    const store = useCartStore()
    const first = store.add({ id: 'c01' }, {}, 1)
    const second = store.setQty(LINE_A.key, 2)
    await flush()

    // 第二笔还在队列里等着，没发出去
    expect(executeCart).toHaveBeenCalledTimes(1)
    expect(store.pending).toBe(true)

    releaseFirst(reply([LINE_A]))
    await first
    await second

    expect(executeCart).toHaveBeenCalledTimes(2)
  })

  it('第二笔带的是第一笔返回的购物车，不是发起时的旧快照', async () => {
    let releaseFirst
    executeCart.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          releaseFirst = resolve
        })
    )
    executeCart.mockResolvedValueOnce(reply([{ ...LINE_A, qty: 2, line_total: 64 }]))

    const store = useCartStore()
    const first = store.add({ id: 'c01' }, {}, 1)
    const second = store.setQty(LINE_A.key, 2)
    await flush()

    releaseFirst(reply([LINE_A]))
    await first
    await second

    const [secondPayload] = executeCart.mock.calls[1]
    expect(secondPayload).toEqual([
      { item_id: 'c01', qty: 1, spec: { sweet: ['标准'], addon: [] } }
    ])
    expect(store.count).toBe(2)
  })

  it('pending 在整个队列排空后才复位，不是第一笔完成就复位', async () => {
    let releaseFirst
    let releaseSecond
    executeCart.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          releaseFirst = resolve
        })
    )
    executeCart.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          releaseSecond = resolve
        })
    )

    const store = useCartStore()
    const first = store.add({ id: 'c01' }, {}, 1)
    const second = store.setQty(LINE_A.key, 2)
    await flush()

    releaseFirst(reply([LINE_A]))
    await first
    // 第一笔已经回来，第二笔还挂着，转圈不能停
    expect(store.pending).toBe(true)

    releaseSecond(reply([{ ...LINE_A, qty: 2, line_total: 64 }]))
    await second
    expect(store.pending).toBe(false)
  })
})

describe('失败处理', () => {
  it('接口失败时提示出来，购物车保持原样，转圈复位', async () => {
    executeCart.mockRejectedValue(new Error('接口返回 500'))
    const store = useCartStore()

    await store.add({ id: 'c01' }, {}, 1)

    expect(store.notice).toBe('接口返回 500')
    expect(store.lines).toEqual([])
    expect(store.pending).toBe(false)
  })

  it('一次失败不会把队列卡死，后面的动作照常执行', async () => {
    executeCart.mockRejectedValueOnce(new Error('网络断了'))
    executeCart.mockResolvedValueOnce(reply([LINE_A]))

    const store = useCartStore()
    await store.add({ id: 'c01' }, {}, 1)
    await store.add({ id: 'c01' }, {}, 1)

    expect(store.lines).toEqual([LINE_A])
    expect(store.pending).toBe(false)
  })

  it('拒绝原因优先于警告，两者都没有就不提示', async () => {
    executeCart.mockResolvedValueOnce(
      reply([], {
        rejected: [{ index: 0, type: 'add_item', message: '这份卖完了' }],
        warnings: [{ index: 1, type: 'set_qty', message: '数量已调整' }]
      })
    )
    const store = useCartStore()
    await store.add({ id: 'c01' }, {}, 1)
    expect(store.notice).toBe('这份卖完了')

    executeCart.mockResolvedValueOnce(reply([]))
    await store.add({ id: 'c01' }, {}, 1)
    expect(store.notice).toBe('')
  })
})

describe('adopt 与清空', () => {
  it('对话接口已经算好了，直接接管，不再多打一次接口', () => {
    const store = useCartStore()
    store.adopt([LINE_A], { count: 1, total: 32 })

    expect(store.lines).toEqual([LINE_A])
    expect(store.count).toBe(1)
    expect(executeCart).not.toHaveBeenCalled()
  })

  it('adopt 收到空值不会把状态改成 undefined', () => {
    const store = useCartStore()
    store.adopt(null, null)
    expect(store.lines).toEqual([])
    expect(store.totals).toEqual({ count: 0, total: 0 })
  })

  it('清空后 isEmpty 为真', async () => {
    executeCart.mockResolvedValue(reply([LINE_A]))
    const store = useCartStore()
    await store.add({ id: 'c01' }, {}, 1)

    executeCart.mockResolvedValue(reply([]))
    await store.clear()

    expect(store.lines).toEqual([])
    expect(store.isEmpty).toBe(true)
  })
})
