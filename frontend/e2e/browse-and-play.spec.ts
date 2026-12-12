import { expect, test } from '@playwright/test'

import { PracticePage } from './pages/PracticePage'
import { WordListPage } from './pages/WordListPage'
import { AUDIO_HOST, mockApi } from './support/mockApi'

test('browse, filter, open a word and play its audio', async ({ page }) => {
  const audioRequests = await mockApi(page)
  const list = new WordListPage(page)
  const practice = new PracticePage(page)

  await list.goto()
  await expect(list.count).toHaveText('3 words')

  await list.filterByCategory('Biology')
  await expect(page).toHaveURL(/category=biology/)
  await expect(list.items).toHaveCount(2)

  await list.open('enzyme')
  await expect(page).toHaveURL(/\/words\/enzyme$/)
  await expect(practice.heading).toHaveText('enzyme')
  await expect(page.getByText('/ˈɛn.zaɪm/')).toBeVisible()
  await expect(page.getByText('EN-zime')).toBeVisible()

  await practice.playNormal.click()
  await expect(practice.status).toHaveText('Playing…')
  expect(audioRequests).toContain(`${AUDIO_HOST}/enzyme-normal.wav`)

  await practice.playSlow.click()
  await expect(practice.status).toHaveText('Playing slowly…')
})

test('words without approved audio say so', async ({ page }) => {
  await mockApi(page)
  const practice = new PracticePage(page)

  await practice.goto('chromosome')
  await expect(practice.playNormal).toBeDisabled()
  await expect(practice.playNormal).toHaveText('Audio not available yet')
})

test('space plays the normal recording', async ({ page }) => {
  const audioRequests = await mockApi(page)
  const practice = new PracticePage(page)

  await practice.goto('enzyme')
  await expect(practice.heading).toHaveText('enzyme')
  await page.keyboard.press('Space')
  await expect(practice.status).toHaveText('Playing…')
  expect(audioRequests).toContain(`${AUDIO_HOST}/enzyme-normal.wav`)
})

test('unknown words show not found, and back navigation keeps filters', async ({ page }) => {
  await mockApi(page)
  const list = new WordListPage(page)

  await new PracticePage(page).goto('does-not-exist')
  await expect(page.getByRole('heading', { name: 'Word not found' })).toBeVisible()

  await list.goto('?category=chemistry')
  await expect(list.items).toHaveCount(1)
  await list.open('catalyst')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('catalyst')
  await page.goBack()
  await expect(page).toHaveURL(/category=chemistry/)
  await expect(list.category).toHaveValue('chemistry')
})
