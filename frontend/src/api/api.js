// Axios 调用模板；复用现有 Vue 项目已安装的 axios。
import axios from 'axios'

export class ApiError extends Error {
  constructor(status, code, message, errors = []) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.errors = errors
  }
}

const http = axios.create({
  baseURL: '/api/v1',
  timeout: 15000,
  withCredentials: true,
})

let csrfToken = ''
let csrfRequest = null
let onUnauthorized = () => {}
const writeMethods = new Set(['post', 'put', 'patch', 'delete'])

export function configureUnauthorizedHandler(handler) {
  onUnauthorized = handler
}

export async function refreshCsrfToken() {
  if (!csrfRequest) {
    csrfRequest = http.get('/auth/csrf')
      .then((data) => {
        csrfToken = data.csrf_token
        return csrfToken
      })
      .finally(() => { csrfRequest = null })
  }
  return csrfRequest
}

http.interceptors.request.use(async (config) => {
  if (writeMethods.has((config.method || 'get').toLowerCase())) {
    if (!csrfToken) await refreshCsrfToken()
    config.headers['X-CSRFToken'] = csrfToken
    if (config.data !== undefined) config.headers['Content-Type'] = 'application/json'
  }
  return config
})

http.interceptors.response.use(
  (response) => {
    if (response.data?.code !== 'OK') {
      throw new ApiError(response.status, 'INVALID_RESPONSE', '后端返回格式与接口规范不一致')
    }
    return response.data.data
  },
  (error) => {
    const status = error.response?.status || 0
    const body = error.response?.data
    const code = body?.code || (status ? 'HTTP_ERROR' : 'NETWORK_ERROR')
    const message = body?.message || (status ? `请求失败（${status}）` : '无法连接后端，请检查服务和代理')
    if (code === 'CSRF_INVALID' || code === 'AUTH_REQUIRED') csrfToken = ''
    if (code === 'AUTH_REQUIRED') onUnauthorized()
    // 不自动重放 POST/PATCH，避免一次操作被执行两次。
    return Promise.reject(new ApiError(status, code, message, body?.errors || []))
  },
)

function promptParams(params = {}) {
  const normalized = { ...params }
  if (Array.isArray(normalized.tag_ids)) {
    if (normalized.tag_ids.length) normalized.tag_ids = normalized.tag_ids.join(',')
    else delete normalized.tag_ids
  }
  return normalized
}

function directoryApi(resource) {
  return {
    list: (params = {}) => http.get(`/${resource}`, { params }),
    get: (id) => http.get(`/${resource}/${id}`),
    async create(data) {
      const created = await http.post(`/${resource}`, data)
      if (!Number.isInteger(created?.id) || created.id <= 0) {
        throw new ApiError(0, 'INVALID_RESPONSE', '接口未返回新记录的编号，请刷新列表确认是否创建成功。')
      }
      return created
    },
    update: (id, data) => http.patch(`/${resource}/${id}`, data),
    remove: (id) => http.delete(`/${resource}/${id}`),
  }
}

export const wenjiApi = {
  register: (credentials) => http.post('/auth/register', credentials),
  async login(credentials) {
    const data = await http.post('/auth/login', credentials)
    csrfToken = data.csrf_token
    return data
  },
  me: () => http.get('/auth/me'),
  async logout() {
    const data = await http.post('/auth/logout')
    csrfToken = data.csrf_token
    return data
  },
  listPrompts: (params = {}, { signal } = {}) => http.get('/prompts', { params: promptParams(params), signal }),
  getPrompt: (id) => http.get(`/prompts/${id}`),
  createPrompt: (data) => http.post('/prompts', data),
  updatePrompt: (id, data) => http.patch(`/prompts/${id}`, data),
  deletePrompt: (id) => http.delete(`/prompts/${id}`),
  setFavorite: (id, enabled) => http.put(`/prompts/${id}/favorite`, { is_favorite: enabled }),
  listVersions: (promptId, params = {}) => http.get(`/prompts/${promptId}/versions`, { params }),
  getVersion: (promptId, versionId) => http.get(`/prompts/${promptId}/versions/${versionId}`),
  restoreVersion: (promptId, versionId, data) => http.post(`/prompts/${promptId}/versions/${versionId}/restore`, data),
  categories: directoryApi('categories'),
  tags: directoryApi('tags'),
  models: directoryApi('models'),
  listResults: (params = {}) => http.get('/results', { params }),
  getResult: (id) => http.get(`/results/${id}`),
  createResult: (data) => http.post('/results', data),
  updateResult: (id, data) => http.patch(`/results/${id}`, data),
  deleteResult: (id) => http.delete(`/results/${id}`),
  statsOverview: () => http.get('/stats/overview'),
  statsCategories: () => http.get('/stats/categories'),
  statsTags: () => http.get('/stats/tags'),
  statsModels: () => http.get('/stats/models'),
  statsIterations: () => http.get('/stats/iterations'),
}
