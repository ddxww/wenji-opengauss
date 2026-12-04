export const colors = ['#64748B', '#2563EB', '#0891B2', '#059669', '#D97706', '#DC2626', '#7C3AED', '#DB2777']
export const sorts = {
  updated_desc: '最近更新',
  updated_asc: '最早更新',
  created_desc: '最近创建',
  created_asc: '最早创建',
}

export function message(error) {
  return error.errors?.[0]?.reason || error.message || '操作失败，请重试。'
}

export function dateLabel(value, timed = false) {
  if (!value) return '—'
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: 'long',
    day: 'numeric',
    ...(timed ? { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' } : {}),
  }).format(new Date(value))
}

export function ratingLabel(value) {
  return value == null ? '未评分' : value + ' 星'
}

export async function allPages(load, params = {}) {
  const items = []
  let page = 1
  let total
  do {
    const response = await load({ ...params, page, page_size: 100 })
    items.push(...response.items)
    total = response.total
    if (!response.items.length) break
    page++
  } while (items.length < total)
  return items
}
