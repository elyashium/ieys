import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api } from '../api'
import { Eyes, Wordmark } from '../brand'
import { cx } from '../ui'
import { Cloud } from './Landing'

/*
 * Getting started, one question per screen: what you want to work on, where, your CV, a check of what was read,
 * and three short questions. Every answer feeds the real preferences the matcher uses; nothing here is decoration.
 */

type Fact = { id: string; kind: string; value: any; inferred?: boolean; origin?: { type?: string; section?: string; excerpt?: string } }
type Parsed = { facts: Fact[]; questions: { id: string; text: string }[]; missing: string[]; notes?: string[] }

const ROLES = ['built', 'co-built', 'worked on', 'led']
const ic = (d: ReactNode) => <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden>{d}</svg>

export const WORK: { id: string; label: string; themes: string[]; icon: ReactNode }[] = [
  { id: 'agents', label: 'AI agents', themes: ['agents'], icon: ic(<><rect x="5" y="8" width="14" height="11" rx="3" /><path d="M12 4v4M9 13h.01M15 13h.01M9.5 16.5h5" /></>) },
  { id: 'voice', label: 'Voice and speech', themes: ['voice'], icon: ic(<><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21" /></>) },
  { id: 'evals', label: 'Evals and RAG', themes: ['evals', 'rag'], icon: ic(<><path d="M4 19V5M4 19h16" /><path d="m8 14 3-3 3 2 5-6" /></>) },
  { id: 'vision', label: 'Vision and robotics', themes: ['vision', 'robotics'], icon: ic(<><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z" /><circle cx="12" cy="12" r="3" /></>) },
  { id: 'drones', label: 'Drones', themes: ['drones', 'robotics'], icon: ic(<><circle cx="5.5" cy="5.5" r="2.5" /><circle cx="18.5" cy="5.5" r="2.5" /><circle cx="5.5" cy="18.5" r="2.5" /><circle cx="18.5" cy="18.5" r="2.5" /><path d="m7.5 7.5 3 3M16.5 7.5l-3 3M7.5 16.5l3-3M16.5 16.5l-3-3" /><rect x="10" y="10" width="4" height="4" rx="1" /></>) },
  { id: 'infra', label: 'Dev tools and infra', themes: ['devtools', 'infra', 'observability'], icon: ic(<><path d="m8 8-4 4 4 4M16 8l4 4-4 4M13.5 5l-3 14" /></>) },
  { id: 'automation', label: 'Automation', themes: ['automation'], icon: ic(<><path d="M4 12a8 8 0 0 1 13.7-5.6L20 9M20 4v5h-5M20 12a8 8 0 0 1-13.7 5.6L4 15M4 20v-5h5" /></>) },
  { id: 'any', label: 'Whatever my projects show', themes: [], icon: ic(<><circle cx="6" cy="12" r="1" /><circle cx="12" cy="12" r="1" /><circle cx="18" cy="12" r="1" /></>) },
]
const PLACES: { id: string; label: string; cities: string[]; icon: ReactNode }[] = [
  { id: 'blr', label: 'Bengaluru', cities: ['Bengaluru'], icon: ic(<><path d="M12 21s-6.5-5.6-6.5-11a6.5 6.5 0 0 1 13 0c0 5.4-6.5 11-6.5 11Z" /><circle cx="12" cy="10" r="2.3" /></>) },
  { id: 'ncr', label: 'Delhi NCR', cities: ['New Delhi'], icon: ic(<><path d="M4 21V10l8-6 8 6v11" /><path d="M9 21v-6h6v6" /></>) },
  { id: 'bom', label: 'Mumbai', cities: ['Mumbai'], icon: ic(<><path d="M3 18c3 0 3-2 6-2s3 2 6 2 3-2 6-2" /><path d="M6 14V7l4-3 4 3v7" /></>) },
  { id: 'hyd', label: 'Hyderabad', cities: ['Hyderabad'], icon: ic(<><path d="M5 21V9h4v12M15 21V9h4v12M3 21h18M9 13h6M7 9V6l5-3 5 3v3" /></>) },
  { id: 'maa', label: 'Chennai', cities: ['Chennai'], icon: ic(<><circle cx="12" cy="12" r="4" /><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6 7 7M17 17l1.4 1.4M5.6 18.4 7 17M17 7l1.4-1.4" /></>) },
  { id: 'any', label: 'Anywhere, or remote', cities: [], icon: ic(<><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3c2.5 2.7 3.5 5.7 3.5 9s-1 6.3-3.5 9c-2.5-2.7-3.5-5.7-3.5-9s1-6.3 3.5-9Z" /></>) },
]
const STEPS = [
  { kicker: 'Only facts you confirm are ever used.', title: <>Drop in <em>your CV.</em></> },
  { kicker: 'Fix your part in each project.', title: <>Is this <em>you?</em></> },
  { kicker: 'Let’s find founders building what you love.', title: <>What do you want to <em>work on?</em></> },
  { kicker: 'Startups in India, ranked by what you share.', title: <>Where would you <em>like to work?</em></> },
  { kicker: 'Optional, but your emails will sound like you.', title: <>Three quick <em>questions.</em></> },
]

export type { Parsed }

export default function Onboard({ initial, onExit, onDone }: { initial?: Parsed | null; onExit: () => void; onDone: () => void }) {
  const [step, setStep] = useState(initial ? 1 : 0)
  // each step starts at the top: after a long project list the next step opened half-scrolled, logo cut off
  useEffect(() => { window.scrollTo({ top: 0 }) }, [step])
  const [work, setWork] = useState<string[]>(['any'])
  const [places, setPlaces] = useState<string[]>(['blr'])
  const [parsed, setParsed] = useState<Parsed | null>(initial ?? null)
  const [facts, setFacts] = useState<Fact[]>(initial?.facts ?? [])
  const [off, setOff] = useState<Set<string>>(() => firstOff(initial?.facts ?? []))
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const read = (p: Parsed) => { setParsed(p); setFacts(p.facts); setOff(firstOff(p.facts)); setStep(1) }

  const projects = facts.filter((f) => f.kind === 'project')
  const fromWork = useMemo(() => [...new Set(projects.filter((p) => !off.has(p.id)).flatMap((p) => p.value.themes ?? []))].filter((t) => t !== 'llm'), [projects, off])
  const chosenThemes = [...new Set(WORK.filter((w) => work.includes(w.id)).flatMap((w) => w.themes))]

  const toggleIn = (list: string[], set: (v: string[]) => void, id: string) => {
    if (id === 'any') return set(list.includes('any') ? [] : ['any'])
    set(list.includes(id) ? list.filter((x) => x !== id) : [...list.filter((x) => x !== 'any'), id])
  }

  async function finish() {
    setError('')
    setBusy('Finding your founders')
    try {
      const cities = places.includes('any') ? [] : [...new Set(PLACES.filter((p) => places.includes(p.id)).flatMap((p) => p.cities))]
      await api('/profile/confirm', { method: 'POST', json: {
        facts: facts.filter((f) => !off.has(f.id)), answers, source_name: 'home',
        prefs: { themes: chosenThemes.length ? chosenThemes : fromWork, cities, remote_ok: places.includes('any'), max_team_size: 50, pay_floor_month: 0 } } })
      onDone()
    } catch (e: any) { setError(e.message); setBusy('') }
  }

  const back = () => (step === 0 ? onExit() : setStep(step - 1))
  const canGo = [false, true, work.length > 0, places.length > 0, true][step]
  const next = () => (step === 4 ? finish() : setStep(step + 1))
  const s = STEPS[step]

  return (
    <div className="relative min-h-[100dvh] overflow-hidden bg-[linear-gradient(var(--sky),var(--hero)_75%)] font-display text-ink">
      <Cloud className="absolute -left-24 top-[38%] w-[300px] opacity-70 md:w-[420px]" />
      <Cloud flip className="absolute -right-20 top-[62%] w-[280px] opacity-60 md:w-[400px]" />
      <header className="relative z-10 flex items-center justify-between px-5 py-5 md:px-8">
        <button onClick={onExit} aria-label="Back to ieys"><Wordmark size={22} /></button>
      </header>

      <main className="relative z-10 mx-auto max-w-[760px] px-4 pb-20 pt-4 md:pt-10">
        <div className="flex items-center gap-3">
          <button onClick={back} aria-label={step === 0 ? 'Back to the home page' : 'Previous question'}
            className="grid size-11 shrink-0 place-items-center rounded-full border border-line bg-surface text-ink shadow-[0_6px_20px_-14px_rgba(40,40,90,.5)] transition hover:border-olive">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="m15 18-6-6 6-6" /></svg>
          </button>
          <div className="flex flex-1 gap-2" role="progressbar" aria-valuemin={1} aria-valuemax={STEPS.length} aria-valuenow={step + 1}>
            {STEPS.map((_, i) => <span key={i} className={cx('h-1 flex-1 rounded-full transition-colors duration-500', i <= step ? 'bg-ink' : 'bg-line')} />)}
          </div>
          <span className="shrink-0 text-[13.5px] tabular-nums text-muted">{step + 1} / {STEPS.length}</span>
        </div>

        <div key={step} className="rise">
          <span className="mt-9 inline-block rounded-full border border-line bg-surface/80 px-3.5 py-1.5 text-[13.5px] text-muted backdrop-blur">{s.kicker}</span>
          <h1 className="mt-4 font-serif text-[40px] leading-[1.08] tracking-[-0.01em] md:text-[50px] [&_em]:italic [&_em]:text-olive">{s.title}</h1>

          <div className="mt-7">
            {busy ? <Working text={busy} /> : (
              <>
                {step === 0 && <CvForm onRead={read} />}
                {step === 2 && <Options items={WORK} chosen={work} onPick={(id) => toggleIn(work, setWork, id)} />}
                {step === 3 && <Options items={PLACES} chosen={places} onPick={(id) => toggleIn(places, setPlaces, id)} />}
                {step === 1 && parsed && <Review facts={facts} off={off} notes={parsed.notes ?? []}
                  onToggle={(id) => setOff((o) => { const n = new Set(o); n.has(id) ? n.delete(id) : n.add(id); return n })}
                  onRole={(id, role) => setFacts((fs) => fs.map((f) => f.id === id ? { ...f, value: { ...f.value, role } } : f))} />}
                {step === 4 && parsed && (
                  <div className="space-y-3">
                    {parsed.questions.map((q, i) => (
                      <label key={q.id} className="block rounded-[22px] border border-line bg-surface p-4 shadow-[0_14px_40px_-32px_rgba(40,40,90,.55)] focus-within:border-olive">
                        <span className="flex items-center gap-2 text-[14.5px] font-medium"><span className="grid size-6 place-items-center rounded-full bg-sunken text-[12px] text-muted">{i + 1}</span>{q.text}</span>
                        <input className="mt-2 w-full bg-transparent text-[15px] outline-none placeholder:text-faint focus-visible:outline-none" placeholder="A sentence is plenty"
                          value={answers[q.id] ?? ''} onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })} />
                      </label>
                    ))}
                  </div>
                )}
              </>
            )}
          </div>

          {error && <p className="mt-4 rounded-2xl bg-bad-soft px-4 py-2.5 text-[13.5px] text-bad">{error}</p>}
          {!busy && step > 0 && (
            <div className="mt-7 flex flex-wrap items-center justify-between gap-3">
              <Badges />
              <button onClick={next} disabled={!canGo}
                className={cx('ml-auto inline-flex items-center gap-2 rounded-full px-7 py-3.5 text-[15.5px] font-medium transition',
                  canGo ? 'bg-olive text-hero shadow-[0_12px_30px_-14px_var(--olive)] hover:bg-olive-deep' : 'cursor-not-allowed bg-lime-soft text-olive-deep/60')}>
                {step === 1 ? 'Looks right' : step === 4 ? 'Find my founders' : 'Continue'} <span aria-hidden>→</span>
              </button>
            </div>
          )}
        </div>
      </main>
    </div>
  )
}

const firstOff = (fs: Fact[]) => new Set(fs.filter((f) => f.origin?.type === 'github' && f.kind === 'project' && !f.value?.summary).map((f) => f.id))

/** Your CV, plus anything that shows your work: GitHub, a site, your LinkedIn text. Used on the landing page and as step one. */
export function CvForm({ onRead }: { onRead: (p: Parsed) => void }) {
  const [file, setFile] = useState<File | null>(null)
  const [text, setText] = useState('')
  const [paste, setPaste] = useState(false)
  const [github, setGithub] = useState('')
  const [site, setSite] = useState('')
  const [linkedin, setLinkedin] = useState('')
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const pick = useRef<HTMLInputElement>(null)
  const ready = !!file || !!text.trim()

  async function read() {
    setError('')
    try {
      setBusy('Reading your CV')
      const fd = new FormData()
      if (file) fd.append('file', file)
      else fd.append('text', text)
      const p = await api<Parsed>('/profile/parse', { method: 'POST', body: fd })
      const links = [github && (github.includes('github.com') ? github : `github.com/${github.replace(/^@/, '')}`), site].filter(Boolean) as string[]
      for (const f of p.facts) if (f.kind === 'link' && f.value?.url) links.push(f.value.url)     // links printed on the CV count too
      if (links.length || linkedin.trim()) {
        setBusy('Reading your GitHub and site')
        const e = await api<{ facts: Fact[]; notes: string[] }>('/profile/enrich', { method: 'POST', json: { facts: p.facts, links, linkedin_text: linkedin } })
        p.facts = e.facts
        p.notes = e.notes
      }
      onRead(p)
    } catch (e: any) { setError(e.message) } finally { setBusy('') }
  }

  if (busy) return <Working text={busy} />
  return (
    <div>
      <button type="button" onClick={() => pick.current?.click()}
        onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); const f = e.dataTransfer.files[0]; if (f) setFile(f) }}
        className={cx('group flex w-full items-center gap-4 rounded-[22px] border-2 border-dashed bg-surface px-5 py-7 text-left transition sm:px-6',
          file ? 'border-olive bg-lime-soft/60' : 'border-line hover:border-olive')}>
        <span className={cx('grid size-14 shrink-0 place-items-center rounded-2xl transition', file ? 'bg-olive text-hero' : 'bg-sunken text-ink group-hover:bg-lime-soft group-hover:text-olive-deep')}>
          {file ? ic(<path d="M5 12.5l4.5 4.5L19 7.5" />) : ic(<><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" /><path d="M14 3v5h5M12 17v-6M9.5 13.5 12 11l2.5 2.5" /></>)}
        </span>
        <span className="min-w-0">
          <span className="block truncate text-[17px] font-medium">{file ? file.name : 'Drop your CV here'}</span>
          <span className="mt-0.5 block text-[13.5px] text-muted">{file ? 'Ready. Click to pick a different file.' : 'PDF up to 8 MB, or click to choose one.'}</span>
        </span>
      </button>
      <input ref={pick} type="file" accept="application/pdf" className="hidden" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
      {!file && (paste
        ? <textarea autoFocus value={text} onChange={(e) => setText(e.target.value)} rows={5} placeholder="Paste your CV text" className={cx(input, 'mt-3 resize-y')} />
        : <button type="button" onClick={() => setPaste(true)} className="mt-2.5 px-1 text-[13.5px] text-muted underline decoration-line underline-offset-4 hover:text-ink">No PDF? Paste the text instead</button>)}

      <p className="mb-2 mt-6 px-1 text-[12px] font-medium uppercase tracking-[0.08em] text-faint">Show your work <span className="font-normal normal-case tracking-normal">· optional, makes the emails sharper</span></p>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field icon={ic(<path d="M9 19c-4.3 1.4-4.3-2.5-6-3m12 5v-3.5c0-1 .1-1.4-.5-2 2.8-.3 5.5-1.4 5.5-6a4.6 4.6 0 0 0-1.3-3.2 4.2 4.2 0 0 0-.1-3.2s-1.1-.3-3.5 1.3a12.3 12.3 0 0 0-6.2 0C6.5 2.8 5.4 3.1 5.4 3.1a4.2 4.2 0 0 0-.1 3.2A4.6 4.6 0 0 0 4 9.5c0 4.6 2.7 5.7 5.5 6-.6.6-.6 1.2-.5 2V21" />)}
          label="GitHub" value={github} onChange={setGithub} placeholder="username" prefix="github.com/" />
        <Field icon={ic(<><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3c2.5 2.7 3.5 5.7 3.5 9s-1 6.3-3.5 9c-2.5-2.7-3.5-5.7-3.5-9s1-6.3 3.5-9Z" /></>)}
          label="Portfolio or site" value={site} onChange={setSite} placeholder="yoursite.dev" />
      </div>
      <details className="group mt-3 rounded-[20px] border border-line bg-surface open:pb-3">
        <summary className="flex cursor-pointer list-none items-center gap-3 px-4 py-3.5 [&::-webkit-details-marker]:hidden">
          <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-sunken text-ink">{ic(<><rect x="3" y="3" width="18" height="18" rx="3" /><path d="M8 10v7M8 7v.01M12 17v-4a2.5 2.5 0 0 1 5 0v4M12 10v7" /></>)}</span>
          <span className="flex-1"><span className="block text-[15px] font-medium">LinkedIn</span><span className="block text-[12.5px] text-muted">Paste your About and Experience. ieys never opens LinkedIn.</span></span>
          <span aria-hidden className="grid size-6 place-items-center rounded-full border border-line text-[13px] text-muted transition group-open:rotate-45">+</span>
        </summary>
        <textarea value={linkedin} onChange={(e) => setLinkedin(e.target.value)} rows={4} aria-label="LinkedIn text" className={cx(input, 'mx-3 w-[calc(100%-1.5rem)] bg-hero')}
          placeholder="About, Experience, anything you want ieys to know" />
      </details>

      {error && <p className="mt-4 rounded-2xl bg-bad-soft px-4 py-2.5 text-[13.5px] text-bad">{error}</p>}
      <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
        <Badges />
        <button onClick={read} disabled={!ready}
          className={cx('ml-auto inline-flex items-center gap-2 rounded-full px-7 py-3.5 text-[15.5px] font-medium transition',
            ready ? 'bg-olive text-hero shadow-[0_12px_30px_-14px_var(--olive)] hover:bg-olive-deep' : 'cursor-not-allowed bg-lime-soft text-olive-deep/60')}>
          Read my CV <span aria-hidden>→</span>
        </button>
      </div>
    </div>
  )
}

function Field({ icon, label, value, onChange, placeholder, prefix }: { icon: ReactNode; label: string; value: string; onChange: (v: string) => void; placeholder: string; prefix?: string }) {
  return (
    <label className="flex min-w-0 items-center gap-3 rounded-[20px] border border-line bg-surface px-4 py-3 transition focus-within:border-olive focus-within:ring-4 focus-within:ring-lime-soft">
      <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-sunken text-ink">{icon}</span>
      <span className="min-w-0 flex-1">
        <span className="block text-[12.5px] text-muted">{label}</span>
        <span className="flex items-center text-[15px]">
          {prefix && <span className="text-faint">{prefix}</span>}
          <input className="min-w-0 flex-1 bg-transparent outline-none placeholder:text-faint focus-visible:outline-none" placeholder={placeholder} value={value} onChange={(e) => onChange(e.target.value)} aria-label={label} />
        </span>
      </span>
    </label>
  )
}

const input = 'w-full rounded-2xl border border-line bg-surface px-4 py-3 text-[14.5px] outline-none transition focus:border-olive focus-visible:outline-none placeholder:text-faint'

function Options({ items, chosen, onPick }: { items: { id: string; label: string; icon: ReactNode }[]; chosen: string[]; onPick: (id: string) => void }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {items.map((it) => {
        const on = chosen.includes(it.id)
        return (
          <button key={it.id} type="button" onClick={() => onPick(it.id)} aria-pressed={on}
            className={cx('flex items-center gap-4 rounded-[20px] border bg-surface px-4 py-4 text-left shadow-[0_14px_40px_-30px_rgba(40,40,90,.55)] transition hover:-translate-y-0.5',
              on ? 'border-olive ring-4 ring-lime-soft' : 'border-line hover:border-olive/50')}>
            <span className={cx('grid size-11 shrink-0 place-items-center rounded-xl transition', on ? 'bg-olive text-hero' : 'bg-sunken text-ink')}>{it.icon}</span>
            <span className="flex-1 text-[16px] font-medium">{it.label}</span>
            <span aria-hidden className={cx('grid size-5 place-items-center rounded-full border transition', on ? 'border-olive bg-olive text-hero' : 'border-line')}>
              {on && <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>}
            </span>
          </button>
        )
      })}
    </div>
  )
}

function Review({ facts, off, notes, onToggle, onRole }: { facts: Fact[]; off: Set<string>; notes: string[]; onToggle: (id: string) => void; onRole: (id: string, role: string) => void }) {
  const projects = facts.filter((f) => f.kind === 'project')
  const name = facts.find((f) => f.kind === 'name')?.value
  const study = facts.filter((f) => f.kind === 'education').map((f) => f.value)
  const jobs = facts.filter((f) => f.kind === 'experience').map((f) => f.value)
  const skills = facts.filter((f) => f.kind === 'skill').map((f) => String(f.value))
  return (
    <div className="space-y-3">
      <div className="rounded-[22px] border border-line bg-surface p-4 shadow-[0_14px_40px_-32px_rgba(40,40,90,.55)]">
        <div className="text-[16px] font-medium">{name ? String(name) : 'Your background'}</div>
        {study.map((s: any, i) => <p key={`s${i}`} className="text-[13.5px] text-muted">{s.degree} · {s.institution}</p>)}
        {jobs.map((w: any, i) => <p key={`w${i}`} className="text-[13.5px] text-muted">{w.role} at {w.company}</p>)}
        {!!skills.length && <div className="mt-2.5 flex flex-wrap gap-1.5">{skills.slice(0, 14).map((k) => <span key={k} className="rounded-full bg-sunken px-2.5 py-0.5 text-[12px]">{k}</span>)}{skills.length > 14 && <span className="px-1 text-[12px] text-faint">+{skills.length - 14}</span>}</div>}
      </div>
      <div className="thin-scroll max-h-[46vh] space-y-2 overflow-y-auto pr-1">
        {projects.map((p) => {
          const on = !off.has(p.id)
          return (
            <div key={p.id} className={cx('flex items-start gap-3 rounded-[20px] border bg-surface px-4 py-3 transition', on ? 'border-line' : 'border-dashed border-line opacity-55')}>
              <button type="button" onClick={() => onToggle(p.id)} aria-pressed={on} aria-label={`${on ? 'Leave out' : 'Use'} ${p.value.name}`}
                className={cx('mt-0.5 grid size-5 shrink-0 place-items-center rounded-full border transition', on ? 'border-olive bg-olive text-hero' : 'border-line')}>
                {on && <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>}
              </button>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <select value={p.value.role ?? 'built'} onChange={(e) => onRole(p.id, e.target.value)} aria-label="your part"
                    className="rounded-full border border-line bg-sunken px-2 py-0.5 text-[12.5px] outline-none focus:border-olive">
                    {ROLES.map((r) => <option key={r}>{r}</option>)}
                  </select>
                  <span className="text-[15px] font-medium">{p.value.name}</span>
                  <span className="text-[11.5px] text-faint">{p.origin?.type ?? 'cv'}</span>
                </div>
                {p.value.summary && <p className="mt-0.5 text-[13.5px] leading-snug text-muted">{p.value.summary}</p>}
              </div>
            </div>
          )
        })}
        {!projects.length && <p className="px-1 text-[13.5px] text-muted">No projects found. Go back and add your GitHub, or paste a fuller CV.</p>}
      </div>
      {notes.length > 0 && <p className="px-1 text-[12px] text-faint">{notes.join(' · ')}</p>}
    </div>
  )
}

function Working({ text }: { text: string }) {
  // a clock and what happens in this step, so a 30 s wait does not look like a hang. No invented percentages.
  const [secs, setSecs] = useState(0)
  useEffect(() => { setSecs(0); const t = setInterval(() => setSecs((n) => n + 1), 1000); return () => clearInterval(t) }, [text])
  const what = /github|site/i.test(text)
    ? 'Reading your public repos and up to three pages of your site, then matching them to your CV projects.'
    : 'Finding your projects, roles and skills, then keeping only lines that appear in your CV word for word.'
  return (
    <div className="flex flex-col items-center py-10 text-center text-ink" aria-live="polite">
      <Eyes size={96} />
      <p className="mt-4 text-[16px]">{text}… <span className="tabular-nums text-muted">{secs}s</span></p>
      <p className="mt-1 max-w-[420px] text-[13px] text-muted">{what} Usually 10 to 30 seconds.</p>
      {secs >= 40 && <p className="mt-2 text-[13px] text-warn">Slower than usual. The model may be busy; it will still finish or tell you what failed.</p>}
    </div>
  )
}

export function Badges() {
  return (
    <div className="flex flex-wrap gap-2">
      {['Free', 'No account', 'Never emails anyone for you'].map((b) => (
        <span key={b} className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface/80 py-1 pl-1 pr-3 text-[12.5px] text-muted backdrop-blur">
          <span aria-hidden className="grid size-5 place-items-center rounded-full bg-good text-hero">
            <svg viewBox="0 0 24 24" width="11" height="11" fill="none" stroke="currentColor" strokeWidth="3.4" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>
          </span>{b}
        </span>
      ))}
    </div>
  )
}
