export class Utf8StreamDecoder {
  private readonly decoder = new TextDecoder('utf-8', {
    fatal: true,
  })

  private finished = false

  push(chunk: Uint8Array): string {
    if (this.finished) {
      throw new Error('Stream decoder is already finished')
    }

    return this.decoder.decode(chunk, { stream: true })
  }

  finish(): string {
    if (this.finished) {
      throw new Error('Stream decoder is already finished')
    }

    this.finished = true
    return this.decoder.decode()
  }
}
