import type { Page } from '@playwright/test'

/**
 * Default empty history fixture for browser tests
 * that do not exercise conversation history.
 */
export async function mockEmptyChatHistory(page: Page) {
  await page.route(
    /\/api\/chat\/sessions(?:\?.*)?$/,
    route => {
      const url = new URL(route.request().url())

      return route.fulfill({
        status: 200,
        json: {
          code: 0,
          message: 'ok',
          data: {
            items: [],
            total: 0,
            page: Number(url.searchParams.get('page') || 1),
            page_size: Number(
              url.searchParams.get('page_size') || 20,
            ),
          },
        },
      })
    },
  )
}
