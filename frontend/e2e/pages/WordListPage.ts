import type { Locator, Page } from '@playwright/test'

export class WordListPage {
  readonly search: Locator
  readonly category: Locator
  readonly difficulty: Locator
  readonly items: Locator
  readonly count: Locator

  constructor(readonly page: Page) {
    this.search = page.getByLabel('Search')
    this.category = page.getByLabel('Category')
    this.difficulty = page.getByLabel('Difficulty')
    this.items = page.getByTestId('word-list').getByRole('link')
    this.count = page.getByText(/^\d+ words?$/)
  }

  async goto(query = ''): Promise<void> {
    await this.page.goto(`/words${query}`)
  }

  async filterByCategory(label: string): Promise<void> {
    await this.category.selectOption({ label })
  }

  async open(word: string): Promise<void> {
    await this.items.filter({ hasText: word }).first().click()
  }
}
