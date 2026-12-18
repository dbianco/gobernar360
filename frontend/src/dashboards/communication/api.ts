import { api, type Query } from '../../api/client'
import { dashboardApi } from '../../platform/dashboardApi'
import type { Account, Achievement, Page, Post, Summary } from './types'

export const KEY = 'communication'

const shared = dashboardApi(KEY, { placeholder: 'query' })
export const { BASE, BASE_PATH, send, useAction } = shared
const { useGet } = shared

export const useSummary = (year: number) => useGet<Summary>('summary', '/summary', { year })
export const useAccounts = () => useGet<Account[]>('accounts', '/accounts')
export const usePosts = (query: Query) => useGet<Page<Post>>('posts', '/posts', query)
export const usePost = (id: string) => useGet<Post>('post', `/posts/${id}`)
export const useAchievements = (year: number) =>
  useGet<Achievement[]>('achievements', '/achievements', { year })

/** For what answers nothing: says that it was done. */
export const done = async (method: 'PUT' | 'DELETE', path: string) => {
  await send(method, path)
  return true
}

export const get = <T>(path: string, query?: Query) => api<T>(`${BASE}${path}`, { query })
