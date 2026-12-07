import { cx } from './ui'

const TONES = ['bg-them-soft text-them', 'bg-accent-soft text-ink', 'bg-good-soft text-good', 'bg-plum-soft text-plum', 'bg-warn-soft text-warn']

/** Initials in a soft colour picked from the name, so the same founder always gets the same colour. */
export function Initials({ name, size = 36, className }: { name: string; size?: number; className?: string }) {
  const parts = (name || '?').trim().split(/\s+/)
  const ini = ((parts[0]?.[0] ?? '') + (parts.length > 1 ? parts[parts.length - 1][0] : '')).toUpperCase()
  let h = 0
  for (const ch of name || '') h = (h * 31 + ch.charCodeAt(0)) >>> 0
  return (
    <span aria-hidden className={cx('inline-grid shrink-0 place-items-center rounded-full font-semibold tracking-wide', TONES[h % TONES.length], className)}
      style={{ width: size, height: size, fontSize: Math.round(size * 0.36) }}>{ini}</span>
  )
}

export const STATUS_TONE: Record<string, string> = {
  verified: 'text-good bg-good-soft', catch_all: 'text-warn bg-warn-soft', unknown: 'text-muted bg-sunken',
  invalid: 'text-bad bg-bad-soft', published: 'text-good bg-good-soft',
}
