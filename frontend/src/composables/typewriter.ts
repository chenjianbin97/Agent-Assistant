/**
 * Typewriter — character-by-character text output with adaptive speed.
 *
 * Pure TypeScript (no Vue dependency). Call onChange callback to notify
 * the owning component when displayedText changes.
 */

export interface TypewriterOptions {
  minInterval: number     // slowest speed (ms/char), default 80
  maxInterval: number     // fastest speed (ms/char), default 10
  queueThreshold: number  // queue length at which speed maxes out, default 30
}

const DEFAULTS: Required<TypewriterOptions> = {
  minInterval: 80,
  maxInterval: 10,
  queueThreshold: 30,
}

export class Typewriter {
  private queue: string[] = []
  private timer: ReturnType<typeof setInterval> | null = null
  private consumedLength = 0
  private opts: Required<TypewriterOptions>

  displayedText = ''
  onChange: (() => void) | null = null

  constructor(opts?: Partial<TypewriterOptions>) {
    this.opts = { ...DEFAULTS, ...opts }
  }

  /** Feed the full source text. Only newly added characters are queued. */
  push(rawText: string): void {
    const delta = rawText.slice(this.consumedLength)
    this.consumedLength = rawText.length
    if (!delta) return

    for (const ch of delta) {
      this.queue.push(ch)
    }
    this._restartTimer()
  }

  /** Immediately output all queued characters. */
  flush(): void {
    while (this.queue.length > 0) {
      this.displayedText += this.queue.shift()!
    }
    this.onChange?.()
    this._clearTimer()
  }

  /** Stop the timer and release resources. */
  destroy(): void {
    this._clearTimer()
    this.onChange = null
  }

  // ── private ──

  private _restartTimer(): void {
    this._clearTimer()
    const interval = this._calcInterval()
    this.timer = setInterval(() => this._tick(), interval)
  }

  private _tick(): void {
    const ch = this.queue.shift()
    if (ch === undefined) {
      // queue drained — slow back down
      this._restartTimer()
      return
    }
    this.displayedText += ch
    this.onChange?.()
  }

  private _calcInterval(): number {
    if (this.queue.length === 0) return this.opts.minInterval
    const ratio = Math.min(1, this.queue.length / this.opts.queueThreshold)
    return this.opts.maxInterval + (this.opts.minInterval - this.opts.maxInterval) * (1 - ratio)
  }

  private _clearTimer(): void {
    if (this.timer !== null) {
      clearInterval(this.timer)
      this.timer = null
    }
  }
}
