import type { Locator, Page } from '@playwright/test'

export class PracticePage {
  readonly heading: Locator
  readonly playNormal: Locator
  readonly playSlow: Locator
  readonly status: Locator

  constructor(readonly page: Page) {
    this.heading = page.getByRole('heading', { level: 1 })
    this.playNormal = page.getByTestId('play-normal')
    this.playSlow = page.getByTestId('play-slow')
    this.status = page.getByTestId('player-status')
  }

  async goto(slug: string): Promise<void> {
    await this.page.goto(`/words/${slug}`)
  }
}
