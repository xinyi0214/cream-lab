/* 网络请求统一入口。组件里不许出现裸 fetch，见 PROJECT_RULES.md 6.3。 */

const TIMEOUT = 8000
/** 对话要等模型，给足时间。后端自身 30 秒超时再加一次重试，这里留余量。 */
const CHAT_TIMEOUT = 45000

async function request(path, options = {}, timeout = TIMEOUT) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeout)

  try {
    const resp = await fetch(path, {
      ...options,
      signal: controller.signal,
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) }
    })
    if (!resp.ok) {
      throw new Error(`接口返回 ${resp.status}`)
    }
    const body = await resp.json()
    if (body.code !== 0) {
      throw new Error(body.message || `接口错误 ${body.code}`)
    }
    return body.data
  } catch (err) {
    if (err.name === 'AbortError') {
      throw new Error('等太久了，后端可能没响应')
    }
    throw err
  } finally {
    clearTimeout(timer)
  }
}

export function fetchMenu() {
  return request('/api/menu')
}

/** 传当前购物车与一批动作，返回服务端重算后的全量购物车。 */
export function executeCart(cart, actions) {
  return request('/api/cart', {
    method: 'POST',
    body: JSON.stringify({ cart, actions })
  })
}

/** 一句话进，返回话术、动作与重算后的购物车。history 是之前所有轮次，focus 是上一轮的注意力。 */
export function sendChat(message, history, cart, focus) {
  return request(
    '/api/chat',
    {
      method: 'POST',
      body: JSON.stringify({ message, history, cart, focus: focus || null })
    },
    CHAT_TIMEOUT
  )
}

/** 结算下单。只传商品、数量、规格，金额由服务端重算，客户端一个价格字段都不传。 */
export function placeOrder(cart, dining, remark) {
  return request('/api/order', {
    method: 'POST',
    body: JSON.stringify({ cart, dining, remark })
  })
}
