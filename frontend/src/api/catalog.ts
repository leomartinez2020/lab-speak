import { client, request, type Category, type WordDetail, type WordPage } from './client'

export interface WordQuery {
  category?: string
  difficulty?: 1 | 2 | 3
  search?: string
  page?: number
}

export function getCategories(): Promise<Category[]> {
  return request(() => client.GET('/api/v1/categories/'))
}

export function listWords(query: WordQuery = {}): Promise<WordPage> {
  return request(() => client.GET('/api/v1/words/', { params: { query } }))
}

export function getWord(slug: string): Promise<WordDetail> {
  return request(() => client.GET('/api/v1/words/{slug}/', { params: { path: { slug } } }))
}
