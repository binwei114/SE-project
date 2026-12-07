import type {
  ChatInteractionFields,
} from '../../src/api/types'

interface ChatSseFixture extends ChatInteractionFields {
  session_id: string
  reply: string
  references: unknown[]
  no_relevant_info: boolean
  degraded?: string[]
  interest_suggestions?: string[]
}

export function sseFrame(
  event: string,
  data: unknown,
): string {
  return `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`
}

export function chatSseBody(data: ChatSseFixture): string {
  const { reply, ...finalData } = data

  return (
    sseFrame('meta', {
      session_id: data.session_id,
    }) +
    sseFrame('delta', {
      text: reply,
    }) +
    sseFrame('done', {
      degraded: [],
      ...finalData,
    })
  )
}
