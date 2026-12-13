/** 后台是独立路径。顾客端只认其它路径，管理界面不进顾客端主包。 */
export function isAdminPath(pathname) {
  const path = (pathname || '').replace(/\/+$/, '')
  return path === '/admin' || path.startsWith('/admin/')
}
