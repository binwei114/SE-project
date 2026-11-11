// @vitest-environment jsdom
import { expect, test } from 'vitest'
import { renderMarkdown } from '../../src/utils/markdown'

function render(content: string) {
  const container = document.createElement('div')
  container.innerHTML = renderMarkdown(content)
  return container
}

test('headings, emphasis, lists, quotations and line breaks are semantic HTML', () => {
  const output = render('## 方向\n\n**人工智能**、*系统*、~~旧方向~~\n下一行\n\n- 第一项\n- 第二项\n\n3. 第三项\n\n> 引文')
  expect(output.querySelector('h2')?.textContent).toBe('方向')
  expect(output.querySelector('strong')?.textContent).toBe('人工智能')
  expect(output.querySelector('em')?.textContent).toBe('系统')
  expect(output.querySelector('s')?.textContent).toBe('旧方向')
  expect(output.querySelectorAll('ul li')).toHaveLength(2)
  expect(output.querySelector('ol')?.start).toBe(3)
  expect(output.querySelector('blockquote')?.textContent).toContain('引文')
  expect(output.querySelector('br')).not.toBeNull()
})

test('tables and both kinds of code blocks have named keyboard-accessible scroll regions', () => {
  const output = render('| 方向 |\n| --- |\n| 系统 |\n\n```html\n<script>example()</script>\n```\n\n    indented code')
  expect(output.querySelector('table th')?.textContent).toBe('方向')
  expect(output.querySelector('table td')?.textContent).toBe('系统')
  expect([...output.querySelectorAll('pre code')].map(item => item.textContent?.trim()))
    .toEqual(['<script>example()</script>', 'indented code'])
  expect(output.querySelectorAll('[role="region"][tabindex="0"][aria-label]')).toHaveLength(3)
  expect(output.querySelector('script')).toBeNull()
})

test.each(['javascript:alert(1)', 'JaVaScRiPt:alert(1)', 'data:text/html,attack', 'vbscript:attack'])
('unsafe link %s is not clickable', href => {
  expect(render(`[链接](${href})`).querySelector('a')).toBeNull()
})

test('raw HTML remains text and images show only their description', () => {
  const output = render('<img src=x onerror=alert(1)>\n\n<script>alert(1)</script>\n\n![图片说明](https://example.com/image.png)')
  expect(output.querySelector('img, script, [onerror]')).toBeNull()
  expect(output.textContent).toContain('<script>alert(1)</script>')
  expect(output.textContent).toContain('图片说明')
})

test('web and relative links open separately with opener protection', () => {
  for (const href of ['https://example.com/profile', '/mentors/12']) {
    const link = render(`[导师](${href})`).querySelector('a')!
    expect(link.getAttribute('href')).toBe(href)
    expect(link.target).toBe('_blank')
    expect(link.rel).toBe('noopener noreferrer')
  }
})

test('plain text, empty answers and citation numbers retain their content', () => {
  expect(renderMarkdown('')).toBe('')
  expect(render('普通回答 [1]，比较 1 < 2').textContent?.trim()).toBe('普通回答 [1]，比较 1 < 2')
})
