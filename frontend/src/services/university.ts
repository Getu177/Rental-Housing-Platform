// 大学搜索服务：统一处理热门列表与名称自动补全请求。
import api from './api'

export interface UniversityOption {
  id: number
  name: string
  name_cn?: string | null
  abbreviation?: string | null
  city?: string | null
  country?: string | null
  latitude?: number | null
  longitude?: number | null
}

export const universityService = {
  async byId(id: number): Promise<UniversityOption | undefined> {
    if (!Number.isSafeInteger(id) || id <= 0) return undefined
    const { data } = await api.get<UniversityOption[]>('/universities', {
      params: { university_id: id, limit: 1 },
    })
    return data?.find((item) => item.id === id)
  },

  search(query = '', limit = 20): Promise<UniversityOption[]> {
    const q = query.trim()
    return api.get<UniversityOption[]>('/universities', {
      params: { ...(q ? { q } : {}), limit },
    }).then((response) => response.data || [])
  },
}
