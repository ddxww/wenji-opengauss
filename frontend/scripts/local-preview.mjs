import { createServer } from 'node:http'
import assert from 'node:assert/strict'
import { createServer as createViteServer } from 'vite'
import { colors } from '../src/workspace/data.js'

const time = '2026-12-01T10:00:00+08:00'
const category = { id: 1, name: '开发与代码', prompt_count: 6 }
const tag = { id: 1, name: '代码', color: '#2563EB', prompt_count: 6 }
const tags = [
  tag,
  { id: 2, name: '数据分析', color: '#0891B2', prompt_count: 0 },
  { id: 3, name: '写作', color: '#D97706', prompt_count: 0 },
]
let nextTagId = Math.max(...tags.map(tag => tag.id)) + 1
let models = [{ id: 1, name: 'Claude 3.7 Sonnet', provider: 'Anthropic', remark: '适合长文分析和代码任务', is_active: true, result_count: 1, referenced_result_count: 1 }]
const prompts = new Map()
let nextVersionId = 1
const version = (id, promptId, number, content, note, createdAt) => ({ id, prompt_id: promptId, version_no: number, content, change_note: note, created_at: createdAt })

function isId(value) {
  return Number.isInteger(value) && value > 0 && value <= 2147483647
}

function validateRelations(form) {
  const errors = []
  if (Object.hasOwn(form, 'category_id') && form.category_id !== null) {
    if (!isId(form.category_id)) errors.push({ field: 'category_id', reason: '分类 ID 必须为正整数或 null。' })
  }
  if (Object.hasOwn(form, 'tag_ids')) {
    const ids = form.tag_ids
    if (!Array.isArray(ids)) {
      errors.push({ field: 'tag_ids', reason: '标签 ID 必须以数组提交。清空标签请使用空数组。' })
    } else {
      const invalidIndex = ids.findIndex(id => !isId(id))
      if (invalidIndex !== -1) errors.push({ field: `tag_ids[${invalidIndex}]`, reason: '标签 ID 必须为正整数。' })
      else if (ids.length > 20 || new Set(ids).size !== ids.length) errors.push({ field: 'tag_ids', reason: '最多关联 20 个不同的标签。' })
    }
  }
  if (errors.length) return [400, null, 'VALIDATION_ERROR', '关联字段校验失败。', errors]
  if ((form.category_id != null && form.category_id !== category.id) || form.tag_ids?.some(id => !tags.some(tag => tag.id === id))) {
    return [404, null, 'RESOURCE_NOT_FOUND', '未找到分类或标签。', []]
  }
}

function applyRelations(prompt, form) {
  if (Object.hasOwn(form, 'category_id')) prompt.category = form.category_id === null ? null : category
  if (Object.hasOwn(form, 'tag_ids')) prompt.tags = form.tag_ids.map(id => tags.find(tag => tag.id === id))
}

function makePrompt(id, form, number = 1, versionId = nextVersionId++) {
  const prompt = { id, title: form.title, description: form.description || '', category: null, tags: [], is_favorite: false, favorited_at: null, created_at: time, updated_at: time, versions: [version(versionId, id, number, form.content, number === 1 ? '初始版本' : '完善指令与格式', time)] }
  applyRelations(prompt, form)
  return prompt
}
const listTitles = ['代码审查助手', '页面需求分析', '产品方向洞察', '会议纪要总结', '英文邮件润色', '书籍阅读笔记']
listTitles.forEach((title, index) => {
  const id = index + 1
  prompts.set(id, makePrompt(id, { title, category_id: 1, tag_ids: [1], description: '帮助整理迭代过程和实际工作结果', content: '你是一个专业的协作助手，请梳理下面的内容，提炼重要信息并给出可执行的建议。\n\n请确保结论清晰。' }, 4, id * 10 + 4))
})
prompts.get(1).versions.push(
  version(13, 1, 3, '请审查下面的代码并给出可执行的修改建议。', '细化审查要求', time),
  version(12, 1, 2, '请指出下面代码中的问题及其影响。', '补充问题影响', time),
  version(11, 1, 1, '请审查下面的代码。', '初始版本', time),
)
nextVersionId = listTitles.length * 10 + 5
const result = { id: 20, title: '课程内容整理结果', prompt: {id: 1, title: listTitles[0]}, model: models[0], version: { id: 14, version_no: 4 }, generated_at: time, created_at: time, rating: 0, input_text: '整理课程内容', output_text: '## 分析\n- 数据库事务\n- 主键和外键', output_preview: '数据库事务、主键和外键', remark: '演示记录' }
const results = new Map([[result.id, result]])
let nextResultId = result.id + 1
function versionDetail(row, item) {
  return {
    ...item,
    is_current: item.id === row.versions[0].id,
    result_count: [...results.values()].filter(result => result.version.id === item.id).length,
    content_preview: item.content.slice(0, 160),
  }
}

const detail = ({ versions, ...p }) => {
  const current = versionDetail({ versions }, versions[0])
  return { ...p, latest_version: current, current_version: current, content_preview: current.content_preview }
}
const send = (res, status, data, code = 'OK', message = 'ok', errors) => { res.writeHead(status, { 'Content-Type': 'application/json' }); res.end(JSON.stringify({ code, message, data, errors })) }
const page = (url, items) => { const p = Number(url.searchParams.get('page') || 1); const n = Number(url.searchParams.get('page_size') || 12); return { items: items.slice((p - 1) * n, p * n), total: items.length, page: p, page_size: n } }

function tagSummary(tag) {
  const count = [...prompts.values()].filter(prompt => prompt.tags.includes(tag)).length
  return { id: tag.id, name: tag.name, color: tag.color, prompt_count: count, referenced_prompt_count: count }
}

function handleTags(res, method, url, rawId, form) {
  const tag = tags.find(tag => tag.id === Number(rawId))
  if (rawId && !tag) return send(res, 404, null, 'RESOURCE_NOT_FOUND', '未找到标签。', [])
  if (method === 'GET') {
    if (tag) return send(res, 200, tagSummary(tag))
    const query = (url.searchParams.get('q') ?? '').trim().toLowerCase()
    return send(res, 200, page(url, tags.filter(tag => tag.name.toLowerCase().includes(query)).map(tagSummary)))
  }
  if (method === 'DELETE' && tag) {
    for (const prompt of prompts.values()) prompt.tags = prompt.tags.filter(item => item !== tag)
    tags.splice(tags.indexOf(tag), 1)
    return send(res, 200, { id: tag.id, deleted: true })
  }
  const creating = method === 'POST' && !rawId
  if (!creating && !(method === 'PATCH' && tag)) return send(res, 405, null, 'METHOD_NOT_ALLOWED', '此地址不支持该请求方式。', [])

  const name = Object.hasOwn(form, 'name') || creating ? (typeof form.name === 'string' ? form.name.trim() : '') : tag.name
  const color = Object.hasOwn(form, 'color') ? form.color : (tag?.color ?? colors[0])
  const errors = []
  if (!name || [...name].length > 30) errors.push({ field: 'name', reason: '请输入 1 至 30 个字符的标签名称。' })
  if (!colors.includes(color)) errors.push({ field: 'color', reason: '请选择有效的标签颜色。' })
  if (errors.length) return send(res, 400, null, 'VALIDATION_ERROR', '标签字段校验失败。', errors)
  if (tags.some(item => item !== tag && item.name === name)) return send(res, 409, null, 'NAME_CONFLICT', '标签名称已存在。', [])

  if (creating) {
    const added = { id: nextTagId++, name, color }
    tags.push(added)
    return send(res, 201, tagSummary(added))
  }
  Object.assign(tag, { name, color })
  return send(res, 200, tagSummary(tag))
}

function saveResult(res, form, existing) {
  const fields = {
    title: existing?.title ?? '',
    version_id: existing?.version.id,
    model_id: existing?.model.id,
    input_text: existing?.input_text,
    output_text: existing?.output_text ?? '',
    remark: existing?.remark ?? '',
    suggestion: existing?.suggestion ?? null,
    rating: existing?.rating ?? null,
    generated_at: existing?.generated_at ?? new Date().toISOString(),
    ...form,
  }
  const errors = []
  if (fields.suggestion !== null && typeof fields.suggestion !== 'string') {
    errors.push({ field: 'suggestion', reason: '建议应为文本或空值。' })
  }
  for (const [field, limit] of [['title', 100], ['input_text', 50000], ['output_text', 100000], ['remark', 1000]]) {
    if (typeof fields[field] !== 'string' || [...fields[field]].length > limit || (field === 'input_text' && !fields[field].trim())) {
      errors.push({ field, reason: field === 'input_text' ? '请输入 1 至 50000 个字符的实际输入。' : `请输入最多 ${limit} 个字符。` })
    }
  }
  if (fields.rating !== null && (typeof fields.rating !== 'number' || fields.rating < 0 || fields.rating > 5 || !Number.isInteger(fields.rating * 2))) {
    errors.push({ field: 'rating', reason: '评分应为 0 至 5 星，步长为 0.5 星。' })
  }
  if (typeof fields.generated_at !== 'string' || !/(?:Z|[+-]\d{2}:\d{2})$/.test(fields.generated_at) || !Number.isFinite(Date.parse(fields.generated_at))) {
    errors.push({ field: 'generated_at', reason: '请输入有效的生成时间。' })
  }
  if (errors.length) return send(res, 400, null, 'VALIDATION_ERROR', '生成记录字段校验失败。', errors)
  if (!fields.output_text.trim() && !fields.remark.trim() && fields.rating === null) {
    return send(res, 400, null, 'VALIDATION_ERROR', '完整输出、评分和备注至少填写一项。')
  }

  const prompt = [...prompts.values()].find(item => item.versions.some(version => version.id === fields.version_id))
  const model = models.find(item => item.id === fields.model_id)
  if (!prompt || !model) return send(res, 404, null, 'RESOURCE_NOT_FOUND', '找不到所选提示词版本或模型。')
  if (existing && prompt.id !== existing.prompt.id) return send(res, 400, null, 'VALIDATION_ERROR', '请选择原提示词下的版本。')
  if (!model.is_active && model.id !== existing?.model.id) return send(res, 409, null, 'MODEL_INACTIVE', '所选模型已停用。')

  const version = prompt.versions.find(item => item.id === fields.version_id)
  const beijingTime = new Date(Date.parse(fields.generated_at) + 8 * 3600000).toISOString().slice(0, 16).replace('T', ' ')
  const titleSuffix = ` · V${version.version_no} · ${beijingTime}`
  const saved = {
    id: existing?.id ?? nextResultId++,
    title: fields.title.trim() || [...prompt.title].slice(0, 100 - titleSuffix.length).join('') + titleSuffix,
    prompt: { id: prompt.id, title: prompt.title },
    version: { id: version.id, version_no: version.version_no },
    model,
    generated_at: fields.generated_at,
    created_at: existing?.created_at ?? new Date().toISOString(),
    input_text: fields.input_text,
    output_text: fields.output_text.trim() ? fields.output_text : '',
    remark: fields.remark.trim() ? fields.remark : '',
    suggestion: fields.suggestion?.trim() ? fields.suggestion : null,
    rating: fields.rating,
    input_preview: fields.input_text.slice(0, 160),
    output_preview: fields.output_text.trim() ? fields.output_text.slice(0, 160) : '',
    remark_preview: fields.remark.trim() ? fields.remark.slice(0, 160) : '',
  }
  results.set(saved.id, saved)
  return send(res, existing ? 200 : 201, saved)
}

function handleResults(res, method, url, id, form) {
  const existing = results.get(id)
  if (method === 'POST' && !id) return saveResult(res, form)
  if (id && !existing) return send(res, 404, null, 'RESOURCE_NOT_FOUND', '未找到生成记录。')
  if (method === 'PATCH' && existing) return saveResult(res, form, existing)
  if (method === 'DELETE' && existing) {
    results.delete(id)
    return send(res, 200, { id, deleted: true })
  }
  if (method !== 'GET') return send(res, 405, null, 'METHOD_NOT_ALLOWED', '此地址不支持该请求方式。')
  if (existing) return send(res, 200, existing)

  const filters = url.searchParams
  const query = (filters.get('q') ?? '').trim().toLowerCase()
  const promptId = Number(filters.get('prompt_id'))
  const modelId = Number(filters.get('model_id'))
  const from = Date.parse(filters.get('generated_from'))
  const before = Date.parse(filters.get('generated_before'))
  const rows = [...results.values()].filter(item => {
    const generatedAt = Date.parse(item.generated_at)
    return (!promptId || item.prompt.id === promptId)
      && (!modelId || item.model.id === modelId)
      && (Number.isNaN(from) || generatedAt >= from)
      && (Number.isNaN(before) || generatedAt < before)
      && (!query || [item.title, item.input_text, item.output_text].some(text => text.toLowerCase().includes(query)))
  })
  rows.sort((a, b) => Date.parse(b.generated_at) - Date.parse(a.generated_at) || b.id - a.id)
  return send(res, 200, page(url, rows))
}

function appendVersion(prompt, content, note) {
  const now = new Date().toISOString()
  const number = prompt.versions[0].version_no + 1
  prompt.versions.unshift(version(nextVersionId++, prompt.id, number, content, note, now))
  prompt.updated_at = now
}

function handleVersions(res, method, url, prompt, rawVersionId, action, form) {
  const source = prompt.versions.find(item => item.id === Number(rawVersionId))
  if (action === 'restore' && method === 'POST') {
    if (!source) return send(res, 404, null, 'RESOURCE_NOT_FOUND', '找不到所选版本。')
    if (!isId(form.base_version_no)) {
      return send(res, 400, null, 'VALIDATION_ERROR', '请提供基准版本号。', [{ field: 'base_version_no', reason: '基准版本号必须为正整数。' }])
    }
    const current = prompt.versions[0]
    if (form.base_version_no !== current.version_no) return send(res, 409, null, 'VERSION_CONFLICT', '当前版本已改变。')
    if (source.content === current.content) return send(res, 409, null, 'VERSION_UNCHANGED', '正文一致，无需恢复。')
    appendVersion(prompt, source.content, `恢复自 V${source.version_no}`)
    return send(res, 201, detail(prompt))
  }
  if (action || method !== 'GET') return send(res, 405, null, 'METHOD_NOT_ALLOWED', '此地址不支持该请求方式。')
  if (!rawVersionId) return send(res, 200, page(url, prompt.versions.map(item => versionDetail(prompt, item))))
  if (!source) return send(res, 404, null, 'RESOURCE_NOT_FOUND', '找不到所选版本。')
  return send(res, 200, versionDetail(prompt, source))
}

createServer(async (req, res) => {
  const url = new URL(req.url, 'http://localhost')
  const m = req.method
  const [, , , resource, rawId, child, rawChild, action] = url.pathname.split('/')
  const id = Number(rawId)
  const hasSession = /(?:^|; )wenji_fixture=qa/.test(req.headers.cookie || '')
  const token = { csrf_token: 'fixture-auth-token' }
  let form
  if (m !== 'GET') {
    let text = ''
    for await (const chunk of req) text += chunk
    form = text ? JSON.parse(text) : {}
  }
  try {
    if (resource === 'health') return send(res, 200, { status: 'up' })
    if (resource === 'auth') {
      if (rawId === 'csrf') return send(res, 200, token)
      if (rawId === 'register') {
        assert.equal(form.password, form.confirm_password)
        return send(res, 201, { username: form.username })
      }
      if (rawId === 'login') { res.setHeader('Set-Cookie', 'wenji_fixture=qa; Path=/; HttpOnly; SameSite=Lax'); return send(res, 200, { ...token, user: { username: '本地测试' } }) }
      if (rawId === 'logout') { res.setHeader('Set-Cookie', 'wenji_fixture=; Max-Age=0; Path=/'); return send(res, 200, token) }
      if (hasSession) return send(res, 200, { username: '本地测试' })
    }
    if (!hasSession) return send(res, 401, null, 'AUTH_REQUIRED', '请登录')
    if (m !== 'GET') assert.equal(req.headers['x-csrftoken'], token.csrf_token)
    if (resource === 'categories') return send(res, 200, page(url, [category]))
    if (resource === 'tags') return handleTags(res, m, url, rawId, form)
    if (resource === 'models') {
      if (m === 'POST') { const newModel = { ...form, id: models.length + 1, result_count: 0, referenced_result_count: 0 }; models.push(newModel); return send(res, 201, newModel) }
      return send(res, 200, page(url, models))
    }
    if (resource === 'results') return handleResults(res, m, url, id, form)
    if (resource === 'stats') {
      const stats = {
        overview: { prompt_count: prompts.size, version_count: 25, iteration_count: 18, result_count: 1, covered_prompt_count: 1, uncovered_prompt_count: prompts.size - 1, coverage_percent: 16.67 },
        categories: { items: [{ category_id: 1, category_name: category.name, prompt_count: 6 }] },
        tags: { items: [{ tag_id: 1, tag_name: tag.name, prompt_count: 6 }] },
        models: { items: [{ model_id: 1, model_name: models[0].name, result_count: 1 }] },
        iterations: { items: [{ prompt_id: 1, title: listTitles[0], current_version_no: 4, iteration_count: 3 }] },
      }
      return send(res, 200, stats[rawId])
    }
    if (resource === 'prompts') {
      if (m === 'POST' && !id) {
        const error = validateRelations(form)
        if (error) return send(res, ...error)
        const next = Math.max(...prompts.keys()) + 1
        const item = makePrompt(next, form)
        prompts.set(next, item)
        return send(res, 201, detail(item))
      }
      if (!id) {
        let rows = [...prompts.values()].reverse().map(detail)
        if (url.searchParams.get('uncategorized')) rows = rows.filter(item => !item.category)
        const categoryId = url.searchParams.get('category_id')
        if (categoryId) rows = rows.filter(item => item.category?.id === Number(categoryId))
        const tagIds = url.searchParams.get('tag_ids')?.split(',').map(Number)
        if (tagIds) rows = rows.filter(item => tagIds.every(id => item.tags.some(tag => tag.id === id)))
        const favorite = url.searchParams.get('is_favorite')
        if (favorite !== null) rows = rows.filter(item => item.is_favorite === (favorite === 'true'))
        const search = url.searchParams.get('q')
        if (search) rows = rows.filter(item => item.title.includes(search) || item.content_preview.includes(search))
        return send(res, 200, page(url, rows))
      }
      const row = prompts.get(id)
      if (!row) return send(res, 404, null, 'RESOURCE_NOT_FOUND', '未找到提示词')
      if (child === 'versions') return handleVersions(res, m, url, row, rawChild, action, form)
      if (child === 'favorite' && m === 'PUT') {
        if (typeof form.is_favorite !== 'boolean') return send(res, 400, null, 'VALIDATION_ERROR', '星标状态必须为布尔值。', [])
        row.is_favorite = form.is_favorite
        row.favorited_at = row.is_favorite ? (row.favorited_at ?? new Date().toISOString()) : null
        return send(res, 200, { prompt_id: id, is_favorite: row.is_favorite, favorited_at: row.favorited_at })
      }
      if (m === 'PATCH') {
        const error = validateRelations(form)
        if (error) return send(res, ...error)
        if (Object.hasOwn(form, 'content')) {
          if (!isId(form.base_version_no)) return send(res, 400, null, 'VALIDATION_ERROR', '编辑正文时请提供基准版本号。', [{ field: 'base_version_no', reason: '基准版本号必须为正整数。' }])
          if (form.base_version_no !== row.versions[0].version_no) return send(res, 409, null, 'VERSION_CONFLICT', '提示词已有更新的版本。', [])
          if (form.content !== row.versions[0].content) appendVersion(row, form.content, form.change_note)
        } else if (Object.hasOwn(form, 'base_version_no') || Object.hasOwn(form, 'change_note')) {
          return send(res, 400, null, 'VALIDATION_ERROR', '修改正文时才可提交基准版本号和修改说明。', [])
        }
        if (form.title) row.title = form.title
        if (Object.hasOwn(form, 'description')) row.description = form.description
        applyRelations(row, form)
      }
      if (m === 'DELETE') { prompts.delete(id); return send(res, 200, { id, deleted: true, deleted_at: time }) }
      return send(res, 200, detail(row))
    }
    send(res, 404, null, 'RESOURCE_NOT_FOUND', '模拟接口未配置')
  } catch (error) {
    console.error(error)
    send(res, 500, null, 'FIXTURE_ASSERTION', error.message)
  }
}).listen(5180, '127.0.0.1')
process.env.WENJI_API_TARGET = 'http://127.0.0.1:5180'
const server = await createViteServer({ server: { port: 5174, strictPort: true, host: '127.0.0.1' } })
await server.listen()
server.printUrls()
