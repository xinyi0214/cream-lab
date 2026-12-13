/* 后台表单的纯函数。不碰 DOM，单测直接跑。 */

export function splitTags(text) {
  return (text || '')
    .split(/[,，、\n]/)
    .map((tag) => tag.trim())
    .filter(Boolean)
}

export function joinTags(tags) {
  return (tags || []).join('，')
}

export function toNumber(value, fallback = 0) {
  const num = Number(value)
  return Number.isFinite(num) ? num : fallback
}

/** 库存表里的规格指纹是纯 key，后台给人看的时候翻成中文分隔符。 */
export function describeSpecKey(specKey) {
  if (!specKey) return '默认库存'
  return specKey
    .split('|')
    .map((part) => {
      const [key, values = ''] = part.split(':')
      return `${key}：${values.split('+').join('、')}`
    })
    .join(' · ')
}

/** 表单里的 draft 深拷贝出来改，取消时直接丢掉，不污染列表。 */
export function clone(value) {
  return JSON.parse(JSON.stringify(value))
}

export function blankItem(catId = '') {
  return {
    cat: catId,
    name: '',
    name_en: '',
    price: 0,
    unit: '份',
    desc: '',
    tags: [],
    specs: [],
    sweet_level: 2,
    allergens: [],
    ingredients: '',
    base_kcal: 0,
    active: true,
    stock: 0
  }
}

export function toItemPayload(draft) {
  return {
    cat: draft.cat,
    name: draft.name.trim(),
    name_en: (draft.name_en || '').trim(),
    price: toNumber(draft.price),
    unit: (draft.unit || '份').trim() || '份',
    desc: (draft.desc || '').trim(),
    tags: Array.isArray(draft.tags) ? draft.tags : splitTags(draft.tags),
    specs: (draft.specs || []).map((group) => ({
      key: group.key.trim(),
      label: group.label.trim(),
      type: group.type === 'multi' ? 'multi' : 'single',
      default: group.default || null,
      max: group.type === 'multi' && group.max ? toNumber(group.max) : null,
      options: (group.options || []).map((option) => ({
        label: option.label.trim(),
        delta: toNumber(option.delta),
        kcal_delta: toNumber(option.kcal_delta)
      }))
    })),
    sweet_level: toNumber(draft.sweet_level, 2),
    allergens: draft.allergens || [],
    ingredients: draft.ingredients || '',
    base_kcal: toNumber(draft.base_kcal),
    active: !!draft.active,
    stock: toNumber(draft.stock)
  }
}

/** 后台表单校验。返回空字符串表示可以提交。 */
export function validateItem(draft) {
  if (!draft.cat) return '先选分类'
  if (!draft.name || !draft.name.trim()) return '商品名不能空'
  if (toNumber(draft.price) <= 0) return '价格要大于零'
  if (toNumber(draft.stock) < 0) return '库存不能是负数'
  for (const group of draft.specs || []) {
    if (!group.key.trim() || !group.label.trim()) return '规格组的 key 和名称都要填'
    if (!group.options || !group.options.length) return `${group.label} 至少要有一个选项`
    for (const option of group.options) {
      if (!option.label || !option.label.trim()) return `${group.label} 有选项没填名字`
    }
  }
  return ''
}

export function blankCombo() {
  return { name: '', name_en: '', desc: '', tags: [], items: [], active: true }
}

export function toComboPayload(draft) {
  return {
    name: draft.name.trim(),
    name_en: (draft.name_en || '').trim(),
    desc: (draft.desc || '').trim(),
    tags: Array.isArray(draft.tags) ? draft.tags : splitTags(draft.tags),
    items: (draft.items || []).map((pick) => ({
      item_id: pick.item_id,
      qty: toNumber(pick.qty, 1)
    })),
    active: !!draft.active
  }
}

export function validateCombo(draft) {
  if (!draft.name || !draft.name.trim()) return '套餐名不能空'
  if (!draft.items || !draft.items.length) return '套餐里至少放一样商品'
  for (const pick of draft.items) {
    if (!pick.item_id) return '套餐里有没选商品的空行'
    if (toNumber(pick.qty, 0) < 1) return '套餐里每样至少一份'
  }
  return ''
}
