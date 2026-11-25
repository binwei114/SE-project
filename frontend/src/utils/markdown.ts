import MarkdownIt from 'markdown-it'
import DOMPurify from 'dompurify'

const markdown = new MarkdownIt({ html: false, breaks: true })

markdown.renderer.rules.link_open = (tokens, index, options, _env, renderer) => {
  tokens[index].attrSet('target', '_blank')
  tokens[index].attrSet('rel', 'noopener noreferrer')
  tokens[index].attrSet('title', '在新标签页打开')
  return renderer.renderToken(tokens, index, options)
}

// Answers may contain untrusted external image URLs; show the description only.
markdown.renderer.rules.image = (tokens, index) => markdown.utils.escapeHtml(tokens[index].content)

const scrollRegion = (label: string, content: string) =>
  `<div class="markdown-scroll" role="region" aria-label="${label}，可横向滚动" tabindex="0">${content}</div>`

markdown.renderer.rules.table_open = () =>
  '<div class="markdown-scroll" role="region" aria-label="表格，可横向滚动" tabindex="0"><table>\n'
markdown.renderer.rules.table_close = () => '</table></div>\n'

for (const rule of ['fence', 'code_block'] as const) {
  const render = markdown.renderer.rules[rule]!
  markdown.renderer.rules[rule] = (...args) => scrollRegion('代码块', render(...args))
}

/** The only HTML sink for AI answer text; sanitize after every renderer rule. */
export function renderMarkdown(content: string): string {
  return DOMPurify.sanitize(markdown.render(content), {
    ALLOWED_TAGS: ['p', 'br', 'strong', 'em', 's', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
      'ul', 'ol', 'li', 'blockquote', 'pre', 'code', 'a', 'table', 'thead', 'tbody',
      'tr', 'th', 'td', 'hr', 'div'],
    ALLOWED_ATTR: ['href', 'title', 'target', 'rel', 'start', 'class', 'role', 'aria-label', 'tabindex'],
    ALLOW_DATA_ATTR: false,
    RETURN_TRUSTED_TYPE: false,
  })
}
