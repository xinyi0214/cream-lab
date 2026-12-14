/* 后台专用请求层。顾客端不引这个文件，打包时也不会带上管理接口。 */

const TIMEOUT = 8000

async function adminRequest(path, token, options = {}, timeout = TIMEOUT) {
  if (!token) throw new Error('还没登录后台')
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeout)

  try {
    const resp = await fetch(path, {
      ...options,
      signal: controller.signal,
      headers: {
        'Content-Type': 'application/json',
        'X-Admin-Token': token,
        ...(options.headers || {})
      }
    })
    const body = await resp.json()
    if (body.code !== 0) {
      throw new Error(body.message || `接口错误 ${body.code}`)
    }
    return body.data
  } catch (err) {
    if (err.name === 'AbortError') {
      throw new Error('等太久了，后端可能没响应', { cause: err })
    }
    throw err
  } finally {
    clearTimeout(timer)
  }
}

export function adminStatus(token) {
  return adminRequest('/api/admin/status', token)
}

/** 后台读全量菜单，含下架商品。顾客端的 /api/menu 看不到它们。 */
export function fetchAdminMenu(token) {
  return adminRequest('/api/admin/menu', token)
}

function bodyOf(method, data) {
  return { method, body: JSON.stringify(data) }
}

export function addMenuItem(data, token) {
  return adminRequest('/api/admin/item', token, bodyOf('POST', data))
}

export function editMenuItem(itemId, data, token) {
  return adminRequest(`/api/admin/item/${encodeURIComponent(itemId)}`, token, bodyOf('PUT', data))
}

export function setItemActive(itemId, active, token) {
  return adminRequest(`/api/admin/item/${encodeURIComponent(itemId)}/active`, token,
    bodyOf('PUT', { active }))
}

export function fetchStock(token) {
  return adminRequest('/api/admin/stock', token)
}

export function updateStock(itemId, specKey, qty, token) {
  return adminRequest(`/api/admin/stock/${encodeURIComponent(itemId)}`, token,
    bodyOf('PUT', { spec_key: specKey, qty }))
}

export function addCombo(data, token) {
  return adminRequest('/api/admin/combo', token, bodyOf('POST', data))
}

export function editCombo(comboId, data, token) {
  return adminRequest(`/api/admin/combo/${encodeURIComponent(comboId)}`, token, bodyOf('PUT', data))
}

export function setComboActive(comboId, active, token) {
  return adminRequest(`/api/admin/combo/${encodeURIComponent(comboId)}/active`, token,
    bodyOf('PUT', { active }))
}

/** 传图是 FormData，不能带 application/json，浏览器自己补 boundary。 */
export async function uploadImage(itemId, file, token) {
  if (!token) throw new Error('还没登录后台')
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 20000)

  try {
    const form = new FormData()
    form.append('file', file)
    const resp = await fetch(`/api/admin/image/${encodeURIComponent(itemId)}`, {
      method: 'POST',
      body: form,
      signal: controller.signal,
      headers: { 'X-Admin-Token': token }
    })
    const body = await resp.json()
    if (body.code !== 0) {
      throw new Error(body.message || `接口错误 ${body.code}`)
    }
    return body.data
  } catch (err) {
    if (err.name === 'AbortError') {
      throw new Error('上传等太久了，网络可能不太好', { cause: err })
    }
    throw err
  } finally {
    clearTimeout(timer)
  }
}

export function resetImage(itemId, token) {
  return adminRequest(`/api/admin/image/${encodeURIComponent(itemId)}`, token,
    { method: 'DELETE' })
}

/** 多图之后删单张，url 指明删哪一张。 */
export function removeOneImage(itemId, url, token) {
  return adminRequest(`/api/admin/image/${encodeURIComponent(itemId)}/one`, token,
    bodyOf('DELETE', { url }))
}

/** 把某张图设成主图，列表卡片用这一张。 */
export function setPrimaryImage(itemId, url, token) {
  return adminRequest(`/api/admin/image/${encodeURIComponent(itemId)}/primary`, token,
    bodyOf('PUT', { url }))
}

/* ---------- 评价管理 ---------- */

export function fetchReviews(token, itemId = '') {
  const query = itemId ? `?item_id=${encodeURIComponent(itemId)}` : ''
  return adminRequest(`/api/admin/reviews${query}`, token)
}

export function replyReview(reviewId, reply, token) {
  return adminRequest(`/api/admin/reviews/${reviewId}/reply`, token,
    bodyOf('POST', { reply }))
}

export function deleteReview(reviewId, token) {
  return adminRequest(`/api/admin/reviews/${reviewId}`, token, { method: 'DELETE' })
}
