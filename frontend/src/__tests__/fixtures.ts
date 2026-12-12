import type { Category, WordDetail, WordListItem, WordPage } from '@/api/client'

export const categories: Category[] = [
  { name: 'Biology', slug: 'biology', word_count: 2 },
  { name: 'Chemistry', slug: 'chemistry', word_count: 1 },
]

export const enzymeItem: WordListItem = {
  slug: 'enzyme',
  text: 'enzyme',
  ipa: '/ˈɛn.zaɪm/',
  respelling: 'EN-zime',
  difficulty: 1,
  category: { slug: 'biology', name: 'Biology' },
}

export function page(results: WordListItem[], extra: Partial<WordPage> = {}): WordPage {
  return { count: results.length, next: null, previous: null, results, ...extra }
}

export function enzymeDetail(
  audio: WordDetail['audio'] = { normal: null, slow: null },
): WordDetail {
  return {
    ...enzymeItem,
    definition: 'A protein that speeds up a chemical reaction in a living organism.',
    example_sentence: 'The enzyme amylase breaks down starch into sugar.',
    audio,
  }
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}
