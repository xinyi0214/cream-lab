import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import * as api from '../api/admin'
import { useAdminPanelStore } from './adminPanel'

vi.mock('../api/admin', () => ({
  fetchAdminMenu: vi.fn(),
  fetchStock: vi.fn(),
  addMenuItem: vi.fn(),
  editMenuItem: vi.fn(),
  setItemActive: vi.fn(),
  updateStock: vi.fn(),
  addCombo: vi.fn(),
  editCombo: vi.fn(),
  setComboActive: vi.fn(),
  uploadImage: vi.fn(),
  resetImage: vi.fn()
}))

const menuData = () => ({
  categories: [{ id: 'cake', name: '蛋糕', icon: 'cake', intro: '' }],
  items: [{ id: 'c01', name: '提拉米苏', cat: 'cake', active: true, specs: [] }],
  combos: []
})

const stockData = () => ({
  rows: [
    { item_id: 'c01', spec_key: '', qty: 12 },
    { item_id: 'c01', spec_key: 'size:大杯', qty: 3 }
  ]
})

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  api.fetchAdminMenu.mockResolvedValue(menuData())
  api.fetchStock.mockResolvedValue(stockData())
})

describe('后台数据 store', () => {
  it('载入全量菜单和库存，含下架商品', async () => {
    const store = useAdminPanelStore()
    const ok = await store.load('tk')
    expect(ok).toBe(true)
    expect(store.items[0].id).toBe('c01')
    expect(store.stockRows).toHaveLength(2)
    expect(store.defaultQty('c01')).toBe(12)
    expect(store.rowsFor('c01')).toHaveLength(2)
  })

  it('载入失败只记错误，不把旧数据清空', async () => {
    const store = useAdminPanelStore()
    await store.load('tk')
    api.fetchAdminMenu.mockRejectedValueOnce(new Error('口令不对'))
    const ok = await store.load('bad')
    expect(ok).toBe(false)
    expect(store.error).toBe('口令不对')
    expect(store.items).toHaveLength(1)
  })

  it('新增走 POST，编辑走 PUT，成功后重取', async () => {
    const store = useAdminPanelStore()
    api.addMenuItem.mockResolvedValue({ id: 'x01' })
    api.editMenuItem.mockResolvedValue({ id: 'c01' })

    await store.saveItem(null, { name: '新蛋糕' }, 'tk')
    expect(api.addMenuItem).toHaveBeenCalledWith({ name: '新蛋糕' }, 'tk')

    await store.saveItem('c01', { name: '改名' }, 'tk')
    expect(api.editMenuItem).toHaveBeenCalledWith('c01', { name: '改名' }, 'tk')
    expect(api.fetchAdminMenu).toHaveBeenCalledTimes(2)
    expect(store.notice).toBe('商品已保存')
  })

  it('下架商品后重取菜单', async () => {
    const store = useAdminPanelStore()
    api.setItemActive.mockResolvedValue({ active: false })
    await store.toggleItem('c01', false, 'tk')
    expect(api.setItemActive).toHaveBeenCalledWith('c01', false, 'tk')
    expect(store.notice).toBe('已下架')
  })

  it('改库存按规格 key 落到具体行', async () => {
    const store = useAdminPanelStore()
    api.updateStock.mockResolvedValue({ ok: true })
    await store.saveStock('c01', 'size:大杯', 5, 'tk')
    expect(api.updateStock).toHaveBeenCalledWith('c01', 'size:大杯', 5, 'tk')
    expect(store.notice).toBe('库存已保存')
  })

  it('写操作失败时记错误，不报成功', async () => {
    const store = useAdminPanelStore()
    api.editMenuItem.mockRejectedValueOnce(new Error('库存不足'))
    const ok = await store.saveItem('c01', { name: '改名' }, 'tk')
    expect(ok).toBe(false)
    expect(store.error).toBe('库存不足')
    expect(store.notice).toBe('')
  })

  it('套餐新增和上下架都带口令', async () => {
    const store = useAdminPanelStore()
    api.addCombo.mockResolvedValue({ id: 'cb6' })
    api.setComboActive.mockResolvedValue({ active: false })
    await store.saveCombo(null, { name: '午后组合' }, 'tk')
    await store.toggleCombo('cb6', false, 'tk')
    expect(api.addCombo).toHaveBeenCalledWith({ name: '午后组合' }, 'tk')
    expect(api.setComboActive).toHaveBeenCalledWith('cb6', false, 'tk')
  })
})
