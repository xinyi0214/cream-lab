/* 网络请求统一入口。组件里不许出现裸 fetch，见 PROJECT_RULES.md 6.3。 */

const TIMEOUT = 8000

async function request(path, options = {}) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), TIMEOUT)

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
      throw new Error('请求超时，后端可能没启动')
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
