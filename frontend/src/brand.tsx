import { useEffect, useRef, useState } from 'react'

/**
 * The ieys mark: a hand-drawn pair of eyes. Outlines are single wobbly strokes that overshoot where they close,
 * like a pen sketch. Pupils look toward the cursor and the eyes blink now and then (both off for reduced motion).
 */
export function Eyes({ size = 40, follow = true, blink = true, className = '' }: { size?: number; follow?: boolean; blink?: boolean; className?: string }) {
  const ref = useRef<SVGSVGElement>(null)
  const [look, setLook] = useState({ x: 0, y: 0 })
  const [closed, setClosed] = useState(false)

  useEffect(() => {
    const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    if (still) return
    const onMove = (e: PointerEvent) => {
      if (!follow || !ref.current) return
      const r = ref.current.getBoundingClientRect()
      const dx = e.clientX - (r.left + r.width / 2)
      const dy = e.clientY - (r.top + r.height / 2)
      const d = Math.hypot(dx, dy) || 1
      const k = Math.min(1, d / 260)
      setLook({ x: (dx / d) * 3.6 * k, y: (dy / d) * 2.6 * k })
    }
    window.addEventListener('pointermove', onMove)
    let t: number
    const schedule = () => {
      t = window.setTimeout(() => {
        setClosed(true)
        window.setTimeout(() => setClosed(false), 140)
        schedule()
      }, 2600 + Math.random() * 3800)
    }
    if (blink) schedule()
    return () => { window.removeEventListener('pointermove', onMove); window.clearTimeout(t) }
  }, [follow, blink])

  const lid = closed ? 'scale(1, 0.08)' : 'scale(1, 1)'
  return (
    <svg ref={ref} width={size} height={size * 0.62} viewBox="0 0 64 40" fill="none" aria-hidden className={className}
      stroke="currentColor" strokeLinecap="round" strokeLinejoin="round">
      <g style={{ transform: lid, transformOrigin: '50% 52%', transition: 'transform 90ms ease-in' }}>
        {/* left eye: starts at the outer corner, closes with a small overshoot */}
        <path d="M3.6 21.4C6.8 11.6 15.9 8.2 23.4 10.6c4.9 1.6 7.6 5.6 8.1 9.4-1.4 6.7-8.3 11.4-15.6 11.1C9.8 30.8 5.4 27.1 4.2 22.6c-.3-1.2.4-2.6 1.6-3.9" strokeWidth="2.3" />
        {/* right eye: a little wider and tilted, the way a hand never repeats itself */}
        <path d="M33.3 19.2c1.8-5.9 8.6-10.2 16.1-9.6 6.6.5 10.6 4.9 11.4 9.9-.8 6.3-7.1 11.6-14.9 11.6-6.6 0-11.3-3.6-12.6-8.6-.2-.9.1-2 .9-2.9" strokeWidth="2.3" />
        <g style={{ transform: `translate(${look.x}px, ${look.y}px)`, transition: 'transform 120ms ease-out' }}>
          <circle cx="17.6" cy="20.6" r="4.6" fill="currentColor" stroke="none" />
          <circle cx="47.1" cy="20.2" r="4.6" fill="currentColor" stroke="none" />
          <circle cx="19.1" cy="18.9" r="1.25" fill="var(--paper, #fbf8f1)" stroke="none" />
          <circle cx="48.6" cy="18.5" r="1.25" fill="var(--paper, #fbf8f1)" stroke="none" />
        </g>
      </g>
      {/* three quick lash strokes over the right eye: the sketch's signature */}
      <path d="M41.8 8.4l-1-3.1M47.2 7.6l.1-3.3M52.6 8.9l1.3-2.9" strokeWidth="1.7" />
    </svg>
  )
}

export function Wordmark({ size = 22 }: { size?: number }) {
  return (
    <span className="flex items-center gap-1.5 text-ink">
      <Eyes size={size * 1.45} />
      <span className="font-hand leading-none" style={{ fontSize: size * 1.25, fontWeight: 700, letterSpacing: '0.01em' }}>ieys</span>
    </span>
  )
}

/** A marker underline drawn under a word, for headings. */
export function Scribble({ className = '' }: { className?: string }) {
  return (
    <svg viewBox="0 0 120 10" preserveAspectRatio="none" aria-hidden className={className} fill="none" stroke="currentColor" strokeLinecap="round">
      <path d="M2 6.5c19-3.2 41-4.4 62-3.6 17 .6 35 1.9 54 .9" strokeWidth="2.6" />
      <path d="M10 8.6c24-1.9 52-2.2 86-.8" strokeWidth="1.6" opacity=".7" />
    </svg>
  )
}
