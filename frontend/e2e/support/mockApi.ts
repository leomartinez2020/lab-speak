import type { Page, Route } from '@playwright/test'

import type { components } from '../../src/types/api'

type WordDetail = components['schemas']['WordDetail']
type WordList = components['schemas']['WordList']

export const AUDIO_HOST = 'https://audio.test'

const biology = { slug: 'biology', name: 'Biology' }
const chemistry = { slug: 'chemistry', name: 'Chemistry' }

export const words: WordDetail[] = [
  {
    slug: 'enzyme',
    text: 'enzyme',
    ipa: '/ˈɛn.zaɪm/',
    respelling: 'EN-zime',
    difficulty: 1,
    category: biology,
    definition: 'A protein that speeds up a chemical reaction in a living organism.',
    example_sentence: 'The enzyme amylase breaks down starch into sugar.',
    audio: { normal: `${AUDIO_HOST}/enzyme-normal.wav`, slow: `${AUDIO_HOST}/enzyme-slow.wav` },
  },
  {
    slug: 'chromosome',
    text: 'chromosome',
    ipa: '/ˈkroʊ.mə.soʊm/',
    respelling: 'KROH-muh-sohm',
    difficulty: 1,
    category: biology,
    definition: 'A thread-like structure of DNA and protein that carries genetic information.',
    example_sentence: 'Human cells usually have 46 chromosomes.',
    audio: { normal: null, slow: null },
  },
  {
    slug: 'catalyst',
    text: 'catalyst',
    ipa: '/ˈkæt.ə.lɪst/',
    respelling: 'KAT-uh-list',
    difficulty: 1,
    category: chemistry,
    definition: 'A substance that speeds up a chemical reaction without being used up.',
    example_sentence: 'Platinum acts as a catalyst in the converter.',
    audio: { normal: null, slow: null },
  },
]

function listItem({ slug, text, ipa, respelling, difficulty, category }: WordDetail): WordList {
  return { slug, text, ipa, respelling, difficulty, category }
}

/** 2 seconds of 24 kHz mono 16-bit silence: a valid WAV the browser can play. */
export function silentWav(seconds = 2, rate = 24_000): Buffer {
  const data = Buffer.alloc(seconds * rate * 2)
  const header = Buffer.alloc(44)
  header.write('RIFF', 0)
  header.writeUInt32LE(36 + data.length, 4)
  header.write('WAVE', 8)
  header.write('fmt ', 12)
  header.writeUInt32LE(16, 16)
  header.writeUInt16LE(1, 20)
  header.writeUInt16LE(1, 22)
  header.writeUInt32LE(rate, 24)
  header.writeUInt32LE(rate * 2, 28)
  header.writeUInt16LE(2, 32)
  header.writeUInt16LE(16, 34)
  header.write('data', 36)
  header.writeUInt32LE(data.length, 40)
  return Buffer.concat([header, data])
}

const json = (route: Route, body: unknown, status = 200) =>
  route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })

/** Serve the catalog API and the audio host from fixtures. Returns requested audio URLs. */
export async function mockApi(page: Page): Promise<string[]> {
  const audioRequests: string[] = []

  await page.route('**/api/v1/categories/', (route) =>
    json(route, [
      { ...biology, word_count: 2 },
      { ...chemistry, word_count: 1 },
    ]),
  )
  await page.route('**/api/v1/words/?*', (route) => {
    const url = new URL(route.request().url())
    const category = url.searchParams.get('category')
    const search = url.searchParams.get('search')?.toLowerCase()
    const results = words
      .filter((w) => !category || w.category.slug === category)
      .filter((w) => !search || w.text.includes(search))
      .map(listItem)
    return json(route, { count: results.length, next: null, previous: null, results })
  })
  await page.route('**/api/v1/words/', (route) =>
    json(route, { count: words.length, next: null, previous: null, results: words.map(listItem) }),
  )
  await page.route(/\/api\/v1\/words\/[^/?]+\/$/, (route) => {
    const slug = new URL(route.request().url()).pathname.split('/').at(-2)
    const word = words.find((w) => w.slug === slug)
    return word ? json(route, word) : json(route, { detail: 'Not found.' }, 404)
  })
  await page.route(`${AUDIO_HOST}/**`, (route) => {
    audioRequests.push(route.request().url())
    return route.fulfill({ status: 200, contentType: 'audio/wav', body: silentWav() })
  })

  return audioRequests
}
