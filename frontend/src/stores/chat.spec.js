import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../api/client', () => ({
  executeCart: vi.fn(),
  fetchMenu: vi.fn(),
  sendChat: vi.fn(),
  placeOrder: vi.fn()
}))

import { sendChat } from '../api/client'
import { useCartStore } from './cart'
import { useChatStore } from './chat'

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

/** 照 /api/chat 的返回结构造一个响应。 */
function reply(text, overrides = {}) {
  return {
    reply: text,
    summary: '',
    actions: [],
    cart: [],
    totals: { count: 0, total: 0 },
    focus: null,
    degraded: false,
    rejected: [],
    warnings: [],
    plan: null,
    ...overrides
  }
}

beforeEach(() => {
  setActivePinia(createPinia())
})

describe('发送与落位', () => {
  it('一问一答两条消息，回复与动作落到助手槽位', async () => {
    sendChat.mockResolvedValue(
      reply('提拉米苏加了1份。', {
        actions: [{ type: 'add_item', item_id: 'c01', qty: 1 }],
        cart: [LINE_A],
        totals: { count: 1, total: 32 },
        focus: { item_id: 'c01', key: LINE_A.key, qty: 1 }
      })
    )
    const chat = useChatStore()
    const cart = useCartStore()

    await chat.send('来一份提拉米苏')

    expect(chat.messages).toHaveLength(2)
    expect(chat.messages[0]).toMatchObject({ role: 'user', text: '来一份提拉米苏' })
    expect(chat.messages[1]).toMatchObject({
      role: 'assistant',
      text: '提拉米苏加了1份。',
      pending: false,
      error: ''
    })
    expect(chat.messages[1].actions).toHaveLength(1)
    expect(chat.focus).toEqual({ item_id: 'c01', key: LINE_A.key, qty: 1 })
    expect(cart.lines).toEqual([LINE_A])
  })

  it('占位槽在等待期间是 pending，history 不把它算进去', async () => {
    let release
    sendChat.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          release = resolve
        })
    )
    const chat = useChatStore()

    const running = chat.send('来一份提拉米苏')

    expect(chat.messages).toHaveLength(2)
    expect(chat.messages[1].pending).toBe(true)
    // 只有用户那句进了历史，空的助手占位不能发给模型
    expect(chat.history).toEqual([{ role: 'user', content: '来一份提拉米苏' }])

    release(reply('好'))
    await running
    expect(chat.messages[1].pending).toBe(false)
  })

  it('空内容与纯空格不发请求', async () => {
    const chat = useChatStore()
    await chat.send('   ')
    await chat.send('')
    expect(sendChat).not.toHaveBeenCalled()
    expect(chat.messages).toHaveLength(0)
  })

  it('上一句还没回来时，新的一句被丢弃', async () => {
    let release
    sendChat.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          release = resolve
        })
    )
    const chat = useChatStore()

    const running = chat.send('第一句')
    await chat.send('第二句')

    expect(sendChat).toHaveBeenCalledTimes(1)
    expect(chat.messages).toHaveLength(2)

    release(reply('好'))
    await running
  })
})

describe('历史与焦点', () => {
  it('第二轮带上去的是第一轮完整的问答', async () => {
    sendChat.mockResolvedValueOnce(reply('第一句的回复'))
    sendChat.mockResolvedValueOnce(reply('第二句的回复'))
    const chat = useChatStore()

    await chat.send('第一句')
    await chat.send('第二句')

    const [, secondHistory] = sendChat.mock.calls[1]
    expect(secondHistory).toEqual([
      { role: 'user', content: '第一句' },
      { role: 'assistant', content: '第一句的回复' }
    ])
  })

  it('上一轮的焦点原样带回，服务端不存会话', async () => {
    const focus = { item_id: 'c01', key: LINE_A.key, qty: 2 }
    sendChat.mockResolvedValueOnce(reply('好', { focus }))
    sendChat.mockResolvedValueOnce(reply('好'))
    const chat = useChatStore()

    await chat.send('来两份提拉米苏')
    await chat.send('再来一个')

    const [, , , secondFocus] = sendChat.mock.calls[1]
    expect(secondFocus).toEqual(focus)
  })

  it('首发时焦点为空，不会带一个假的焦点上去', async () => {
    sendChat.mockResolvedValueOnce(reply('好'))
    const chat = useChatStore()
    await chat.send('你好')

    const [, , , focus] = sendChat.mock.calls[0]
    expect(focus).toBeNull()
  })

  it('下单后 reset 把消息与焦点一起清掉', async () => {
    sendChat.mockResolvedValueOnce(reply('好', { focus: { item_id: 'c01' } }))
    const chat = useChatStore()
    await chat.send('来一份提拉米苏')

    chat.reset()
    expect(chat.messages).toEqual([])
    expect(chat.focus).toBeNull()
  })
})

describe('失败处理', () => {
  it('接口报错时助手槽位落错误，话说得通，转圈复位', async () => {
    sendChat.mockRejectedValue(new Error('等太久了，后端可能没响应'))
    const chat = useChatStore()

    await chat.send('来一份提拉米苏')

    expect(chat.messages[1].error).toBe('等太久了，后端可能没响应')
    expect(chat.messages[1].text).toBe('这句没能发出去。')
    expect(chat.messages[1].pending).toBe(false)
    expect(chat.pending).toBe(false)
  })

  it('失败的那句不会冒充成功回复进历史', async () => {
    sendChat.mockRejectedValueOnce(new Error('接口返回 500'))
    sendChat.mockResolvedValueOnce(reply('好'))
    const chat = useChatStore()

    await chat.send('坏的那句')
    await chat.send('好的那句')

    const [, history] = sendChat.mock.calls[1]
    expect(history.some((message) => message.content === '这句没能发出去。')).toBe(false)
  })

  it('失败之后还能继续发，不卡死', async () => {
    sendChat.mockRejectedValueOnce(new Error('断网'))
    sendChat.mockResolvedValueOnce(reply('第二句成功了'))
    const chat = useChatStore()

    await chat.send('第一句')
    await chat.send('第二句')

    expect(chat.messages).toHaveLength(4)
    expect(chat.messages[3].text).toBe('第二句成功了')
    expect(chat.pending).toBe(false)
  })
})

describe('被拦下的动作怎么提示', () => {
  it('只有问句记录时不弹提示条', async () => {
    sendChat.mockResolvedValue(
      reply('双人下午茶里有：草莓千层、抹茶卷、拿铁、冰美式。', {
        rejected: [{ index: 0, type: 'ask', message: '这句是在问，不是点单，没动购物车' }]
      })
    )
    const chat = useChatStore()
    const cart = useCartStore()

    await chat.send('双人下午茶里有什么')

    expect(chat.messages[1].text).toContain('草莓千层')
    expect(cart.notice).toBe('')
  })

  it('有真的动作被拒时，提示条照旧显示那条', async () => {
    sendChat.mockResolvedValue(
      reply('菜单里没有榴莲千层。', {
        rejected: [
          { index: 0, type: 'ask', message: '这句是在问，不是点单，没动购物车' },
          { index: 1, type: 'add_item', message: '原话里没有点这一样' }
        ]
      })
    )
    const chat = useChatStore()
    const cart = useCartStore()

    await chat.send('来一份榴莲千层')

    expect(cart.notice).toBe('原话里没有点这一样')
  })
})
