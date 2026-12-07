import { useEffect, useRef, useState, type ReactNode } from 'react'
import { CONTACT_LABEL, type Component, type Evidence } from './api'

export function cx(...c: (string | false | null | undefined)[]) {
  return c.filter(Boolean).join(' ')
}

type Tone = 'neutral' | 'accent' | 'good' | 'warn' | 'bad'
const TONE: Record<Tone, string> = {
  neutral: 'bg-sunken text-muted border-line',
  accent: 'bg-accent-soft text-accent border-transparent',
  good: 'bg-good-soft text-good border-transparent',
  warn: 'bg-warn-soft text-warn border-transparent',
  bad: 'bg-bad-soft text-bad border-transparent',
}

export function Badge({ tone = 'neutral', children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  return (
    <span title={title} className={cx('inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11.5px] font-medium whitespace-nowrap', TONE[tone])}>
      {children}
    </span>
  )
}

export function Button({ variant = 'secondary', className, ...p }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'ghost' | 'danger' }) {
  const v = {
    primary: 'bg-accent text-accent-ink hover:opacity-90 border-transparent',
    secondary: 'bg-surface text-ink border-line hover:bg-sunken',
    ghost: 'bg-transparent text-muted border-transparent hover:bg-sunken hover:text-ink',
    danger: 'bg-surface text-bad border-line hover:bg-bad-soft',
  }[variant]
  return <button {...p} className={cx('inline-flex items-center justify-center gap-1.5 rounded-md border px-3 py-1.5 text-[13px] font-medium transition disabled:opacity-50 disabled:cursor-not-allowed', v, className)} />
}

export function Card({ children, className, title, action }: { children: ReactNode; className?: string; title?: ReactNode; action?: ReactNode }) {
  return (
    <section className={cx('rounded-lg border border-line bg-surface', className)}>
      {title && (
        <header className="flex items-center justify-between gap-2 border-b border-line px-4 py-2.5">
          <h3 className="text-[13px] font-semibold">{title}</h3>
          {action}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  )
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-line bg-surface px-6 py-12 text-center">
      <p className="font-semibold">{title}</p>
      {children && <div className="mx-auto mt-1.5 max-w-md text-muted">{children}</div>}
    </div>
  )
}

export function Spinner() {
  return <span className="inline-block h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent align-[-2px]" />
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="rounded-lg border border-line bg-surface px-4 py-3" title={hint}>
      <div className="text-[11.5px] font-medium uppercase tracking-wide text-faint">{label}</div>
      <div className="mt-0.5 text-xl font-semibold tabular-nums">{value}</div>
      {hint && <div className="mt-0.5 text-[12px] text-muted">{hint}</div>}
    </div>
  )
}

export function ExtLink({ href, children }: { href?: string | null; children?: ReactNode }) {
  if (!href) return <>{children}</>
  return <a href={href} target="_blank" rel="noreferrer" className="text-accent underline decoration-accent/30 underline-offset-2 hover:decoration-accent break-all">{children ?? href.replace(/^https?:\/\/(www\.)?/, '')}</a>
}

/** Click (or focus + Enter) to open; works on touch and keyboard, not only hover. */
export function Popover({ trigger, children, align = 'left', width = 'w-80' }: { trigger: ReactNode; children: ReactNode; align?: 'left' | 'right'; width?: string }) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLSpanElement>(null)
  useEffect(() => {
    if (!open) return
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === 'Escape' : !ref.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', close)
    return () => { document.removeEventListener('mousedown', close); document.removeEventListener('keydown', close) }
  }, [open])
  return (
    <span ref={ref} className="relative inline-block">
      <span role="button" tabIndex={0} aria-expanded={open} onClick={(e) => { e.stopPropagation(); setOpen(!open) }}
        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setOpen(!open) } }}>{trigger}</span>
      {open && (
        <div onClick={(e) => e.stopPropagation()} className={cx('absolute z-30 mt-1.5 rounded-lg border border-line bg-surface p-3 text-left shadow-lg', width, align === 'right' ? 'right-0' : 'left-0', 'max-w-[calc(100vw-32px)]')}>
          {children}
        </div>
      )}
    </span>
  )
}

export function EvidenceList({ evidence }: { evidence: Evidence[] }) {
  if (!evidence.length) return <p className="text-muted">No evidence attached.</p>
  return (
    <ul className="space-y-2.5">
      {evidence.map((e, i) => (
        <li key={i} className="text-[12.5px]">
          <div className="mb-0.5"><Badge tone={e.side === 'me' ? 'accent' : 'neutral'}>{e.side === 'me' ? 'you' : 'them'}</Badge></div>
          <div>{e.text}</div>
          {e.excerpt && <blockquote className="mt-1 border-l-2 border-line pl-2 text-muted">“{e.excerpt.slice(0, 220)}{e.excerpt.length > 220 ? '…' : ''}”</blockquote>}
          <div className="mt-0.5 text-faint">{e.url ? <ExtLink href={e.url}>source</ExtLink> : e.source || 'your CV'}</div>
        </li>
      ))}
    </ul>
  )
}

export function ReasonChip({ c }: { c: Component }) {
  return (
    <Popover width="w-96" trigger={
      <span className="inline-flex max-w-full cursor-pointer items-center gap-1 rounded-md border border-line bg-sunken px-2 py-0.5 text-[12px] text-ink hover:border-accent">
        <span className="truncate">{c.reason}</span>
        <span className="shrink-0 font-semibold text-accent tabular-nums">+{c.points}</span>
      </span>}>
      <div className="mb-2 text-[12px] font-semibold">Why: {c.reason}</div>
      <EvidenceList evidence={c.evidence} />
    </Popover>
  )
}

const KEY_LABEL: Record<string, string> = {
  skills_stack: 'Skills and product', shared_org: 'Shared company or org', startup_fit: 'Startup fit',
  education_place: 'School or place', interests: 'Your interests', reachability: 'Reachability',
}

export function ScoreBreakdown({ components, unknowns }: { components: Component[]; unknowns: string[] }) {
  return (
    <div className="space-y-1.5 text-[12.5px]">
      {components.map((c) => (
        <div key={c.key}>
          <div className="flex justify-between gap-3"><span>{KEY_LABEL[c.key] ?? c.key}</span><span className="tabular-nums text-muted">{c.points}/{c.max}</span></div>
          <div className="mt-0.5 h-1.5 rounded bg-sunken"><div className="h-1.5 rounded bg-accent" style={{ width: `${(100 * c.points) / Math.max(1, c.max)}%` }} /></div>
          {c.reason && <div className="mt-0.5 text-faint">{c.reason}</div>}
        </div>
      ))}
      {unknowns.length > 0 && <div className="pt-1 text-warn">Unknown, scored 0: {unknowns.join(', ')}</div>}
    </div>
  )
}

export function ScorePill({ score, components, unknowns }: { score: number; components: Component[]; unknowns: string[] }) {
  return (
    <Popover align="right" width="w-72" trigger={
      <span className="inline-flex cursor-pointer items-center gap-2" aria-label={`score ${score} of 100, show breakdown`}>
        <span className="h-1.5 w-14 rounded bg-sunken"><span className="block h-1.5 rounded bg-accent" style={{ width: `${score}%` }} /></span>
        <span className="w-6 text-right font-semibold tabular-nums">{score}</span>
      </span>}>
      <div className="mb-2 text-[12px] font-semibold">Score {score} / 100</div>
      <ScoreBreakdown components={components} unknowns={unknowns} />
    </Popover>
  )
}

export function ContactBadge({ label, reason }: { label: string; reason?: string | null }) {
  const tone: Record<string, Tone> = { verified: 'good', published_named: 'good', published_for_applicants: 'good', catch_all: 'warn', pattern_supported: 'accent', pattern_guess: 'neutral', unknown: 'neutral', invalid: 'bad', none: 'bad' }
  return <Badge tone={tone[label] ?? 'neutral'} title={reason ?? undefined}>{CONTACT_LABEL[label] ?? label}</Badge>
}

export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [state, set] = useState<{ data?: T; error?: string; loading: boolean }>({ loading: true })
  const [tick, setTick] = useState(0)
  useEffect(() => {
    let live = true
    set((s) => ({ ...s, loading: true }))
    fn().then((data) => live && set({ data, loading: false })).catch((e) => live && set({ error: e.message, loading: false }))
    return () => { live = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick])
  return { ...state, reload: () => setTick((t) => t + 1) }
}
