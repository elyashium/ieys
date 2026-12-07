import { useEffect, useMemo, useRef, useState } from 'react'
import { api, type Ranked } from '../api'
import { Initials } from '../avatar'
import { cx } from '../ui'
import Landing from './Landing'

type Fact = { id: string; kind: string; value: any; inferred?: boolean; origin?: { type?: string; section?: string; excerpt?: string } }
type Parsed = { facts: Fact[]; questions: { id: string; text: string }[]; missing: string[] }
const CITIES = ['Bengaluru', 'New Delhi', 'Mumbai', 'Hyderabad', 'Chennai']
const ROLES = ['built', 'co-built', 'worked on', 'led']

export const field = 'w-full rounded-xl border border-line bg-surface px-3.5 py-2.5 text-[14px] outline-none transition focus:border-ink placeholder:text-faint'

const ONLINE = !['localhost', '127.0.0.1'].includes(window.location.hostname)

/** #home is always the landing page (with the CV form at the end). #founders is the ranked list once a profile exists. */
export default function Home({ view, go, hasProfile, onProfile, onLanding, onSettings }: { view: 'home' | 'founders'; go: (r: string) => void; hasProfile: boolean; onProfile: () => void; onLanding: (on: boolean) => void; onSettings: () => void }) {
  const [confirming, setConfirming] = useState<Parsed | null>(null)
  const landing = view === 'home' && !confirming
  useEffect(() => { onLanding(landing); window.scrollTo(0, 0) }, [landing])
  useEffect(() => () => onLanding(false), [])

  if (landing) return <Landing online={ONLINE} hasProfile={hasProfile} onSettings={onSettings} start={<Intro onParsed={setConfirming} />} />
  return (
    <div className={cx('mx-auto w-full px-4 pb-24', view === 'founders' ? 'max-w-[1040px]' : 'max-w-[720px]')}>
      {view === 'home' && confirming && <Confirm parsed={confirming} onBack={() => setConfirming(null)} onDone={() => { onProfile(); setConfirming(null); go('founders') }} />}
      {view === 'founders' && <People go={go} onRedo={() => go('home')} />}
    </div>
  )
}

function Hero({ title, sub }: { title: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <div className="pb-10 pt-12 text-center font-display md:pt-16">
      <h1 className="text-[40px] font-medium leading-[1.04] tracking-[-0.03em] md:text-[58px] [&_em]:font-serif [&_em]:font-normal [&_em]:tracking-[-0.01em] [&_em]:text-olive">{title}</h1>
      {sub && <p className="mx-auto mt-4 max-w-[540px] text-[16px] leading-relaxed text-muted">{sub}</p>}
    </div>
  )
}

// --- 1. you -------------------------------------------------------------------------------------------------
function Intro({ onParsed }: { onParsed: (p: Parsed) => void }) {
  const [file, setFile] = useState<File | null>(null)
  const [text, setText] = useState('')
  const [github, setGithub] = useState('')
  const [site, setSite] = useState('')
  const [linkedin, setLinkedin] = useState('')
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const pick = useRef<HTMLInputElement>(null)

  async function read() {
    setError('')
    try {
      setBusy('reading your cv')
      const fd = new FormData()
      if (file) fd.append('file', file)
      else fd.append('text', text)
      const p = await api<Parsed>('/profile/parse', { method: 'POST', body: fd })
      const links = [github && (github.includes('github.com') ? github : `github.com/${github.replace(/^@/, '')}`), site].filter(Boolean) as string[]
      // links printed on the CV count too
      for (const f of p.facts) if (f.kind === 'link' && f.value?.url) links.push(f.value.url)
      if (links.length || linkedin.trim()) {
        setBusy('reading your github and site')
        const e = await api<{ facts: Fact[]; notes: string[] }>('/profile/enrich', { method: 'POST', json: { facts: p.facts, links, linkedin_text: linkedin } })
        p.facts = e.facts
        ;(p as any).notes = e.notes
      }
      onParsed(p)
    } catch (e: any) { setError(e.message) } finally { setBusy('') }
  }

  const [paste, setPaste] = useState(false)
  const ready = !!file || !!text.trim()
  return (
    <div className="rounded-[30px] border border-line bg-surface/90 p-3 font-display shadow-[0_30px_80px_-40px_rgba(40,40,90,.45)] backdrop-blur-md sm:p-4">
      <button type="button" onClick={() => pick.current?.click()}
        onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); const f = e.dataTransfer.files[0]; if (f) setFile(f) }}
        className={cx('group flex w-full items-center gap-4 rounded-[22px] border-2 border-dashed px-5 py-6 text-left transition sm:px-6',
          file ? 'border-olive bg-lime-soft' : 'border-line hover:border-olive hover:bg-lime-soft/60')}>
        <span className={cx('grid size-14 shrink-0 place-items-center rounded-2xl transition', file ? 'bg-olive text-hero' : 'bg-lime-soft text-olive group-hover:bg-olive group-hover:text-hero')}>
          {file
            ? <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>
            : <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" /><path d="M14 3v5h5" /><path d="M12 17v-6M9.5 13.5 12 11l2.5 2.5" /></svg>}
        </span>
        <span className="min-w-0">
          <span className="block truncate text-[17px] font-medium tracking-[-0.01em]">{file ? file.name : 'Drop your CV here'}</span>
          <span className="mt-0.5 block text-[13.5px] text-muted">{file ? 'Ready to read. Click to pick a different file.' : 'PDF up to 8 MB, or click to choose one.'}</span>
        </span>
      </button>
      <input ref={pick} type="file" accept="application/pdf" className="hidden" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />

      <div className="space-y-2.5 px-1 pt-3 sm:px-2">
        {!file && (paste
          ? <textarea autoFocus value={text} onChange={(e) => setText(e.target.value)} rows={4} placeholder="Paste your CV text" className={cx(soft, 'resize-y')} />
          : <button type="button" onClick={() => setPaste(true)} className="text-[13.5px] text-muted underline decoration-line underline-offset-4 hover:text-ink">No PDF? Paste the text instead</button>)}
        <div className="grid gap-2.5 sm:grid-cols-2">
          <label className={cx(soft, 'flex items-center gap-1 focus-within:border-olive')}>
            <span className="text-faint">github.com/</span>
            <input className="min-w-0 flex-1 bg-transparent outline-none placeholder:text-faint" placeholder="username" value={github} onChange={(e) => setGithub(e.target.value)} aria-label="GitHub username" />
          </label>
          <input className={soft} placeholder="Your site or portfolio" value={site} onChange={(e) => setSite(e.target.value)} aria-label="Portfolio or personal site" />
        </div>
        <details className="group">
          <summary className="flex cursor-pointer list-none items-center gap-2 text-[13.5px] text-muted hover:text-ink [&::-webkit-details-marker]:hidden">
            <span aria-hidden className="grid size-5 place-items-center rounded-full border border-line text-[12px] transition group-open:rotate-45">+</span>
            Add your LinkedIn text
          </summary>
          <textarea value={linkedin} onChange={(e) => setLinkedin(e.target.value)} rows={4} className={cx(soft, 'mt-2')}
            placeholder="Paste your About and Experience. ieys never opens LinkedIn, since their terms forbid it." />
        </details>
        {error && <p className="rounded-2xl bg-bad-soft px-4 py-2.5 text-[13.5px] text-bad">{error}</p>}
      </div>

      <button disabled={!!busy || !ready} onClick={read}
        className={cx('mt-4 flex w-full items-center justify-center gap-2 rounded-full py-4 text-[16px] font-medium transition',
          ready && !busy ? 'bg-olive text-hero shadow-[0_12px_30px_-14px_var(--olive)] hover:bg-olive-deep' : 'cursor-not-allowed bg-lime-soft text-olive-deep/70')}>
        {busy ? `${busy[0].toUpperCase()}${busy.slice(1)}…` : <>Read my CV <span aria-hidden>→</span></>}
      </button>
    </div>
  )
}

const soft = 'w-full rounded-2xl border border-line bg-hero px-4 py-3 text-[14.5px] outline-none transition focus:border-olive placeholder:text-faint'

// --- 2. confirm -----------------------------------------------------------------------------------------------
function Confirm({ parsed, onBack, onDone }: { parsed: Parsed; onBack: () => void; onDone: () => void }) {
  const [facts, setFacts] = useState<Fact[]>(parsed.facts)
  const [off, setOff] = useState<Set<string>>(() => new Set(parsed.facts.filter((f) => f.origin?.type === 'github' && f.kind === 'project' && !(f.value?.summary)).map((f) => f.id)))
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [cities, setCities] = useState<string[]>(['Bengaluru'])
  const [busy, setBusy] = useState(false)
  const notes: string[] = (parsed as any).notes ?? []
  const projects = facts.filter((f) => f.kind === 'project')
  const name = facts.find((f) => f.kind === 'name')?.value
  const skills = facts.filter((f) => f.kind === 'skill').map((f) => String(f.value))
  const study = facts.filter((f) => f.kind === 'education').map((f) => f.value)
  const work = facts.filter((f) => f.kind === 'experience').map((f) => f.value)
  const setRole = (id: string, role: string) => setFacts((fs) => fs.map((f) => f.id === id ? { ...f, value: { ...f.value, role } } : f))
  const toggle = (id: string) => setOff((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n })
  const themes = useMemo(() => [...new Set(projects.filter((p) => !off.has(p.id)).flatMap((p) => p.value.themes ?? []))].filter((t) => t !== 'llm'), [projects, off])

  async function confirm() {
    setBusy(true)
    try {
      await api('/profile/confirm', { method: 'POST', json: {
        facts: facts.filter((f) => !off.has(f.id)), answers, source_name: 'home',
        prefs: { themes, cities, remote_ok: true, max_team_size: 50, pay_floor_month: 0 } } })
      onDone()
    } finally { setBusy(false) }
  }

  return (
    <>
      <Hero title={<>Here's what I read{name ? <>, <em>{String(name).split(' ')[0]}.</em></> : '.'}</>}
        sub="Only what you keep here is ever used in an email. Fix your part in each project: a team project should say “worked on”." />
      <div className="space-y-4">
        <section className="rounded-3xl border border-line bg-surface p-5">
          <h2 className="mb-3 font-display text-[22px] font-medium tracking-[-0.015em]">Your work</h2>
          <ul className="divide-y divide-line">
            {projects.map((p) => (
              <li key={p.id} className={cx('flex items-start gap-3 py-3', off.has(p.id) && 'opacity-45')}>
                <input type="checkbox" checked={!off.has(p.id)} onChange={() => toggle(p.id)} className="mt-1.5 h-4 w-4" aria-label={`use ${p.value.name}`} />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <select value={p.value.role ?? 'built'} onChange={(e) => setRole(p.id, e.target.value)} className="rounded-md border border-line bg-bg px-1.5 py-0.5 text-[12.5px]" aria-label="your part">
                      {ROLES.map((r) => <option key={r}>{r}</option>)}
                    </select>
                    <span className="font-medium">{p.value.name}</span>
                    <span className="rounded-full bg-sunken px-2 py-0.5 text-[11px] text-faint">{p.origin?.type ?? 'cv'}</span>
                    {(p.value.repo || p.value.url) && <a href={p.value.repo || p.value.url} target="_blank" rel="noreferrer" className="text-[12px] text-muted underline underline-offset-2">link</a>}
                  </div>
                  <p className="mt-0.5 text-[13.5px] text-muted">{p.value.summary}</p>
                </div>
              </li>
            ))}
          </ul>
          {notes.length > 0 && <p className="mt-3 text-[12px] text-faint">{notes.join(' · ')}</p>}
        </section>
        <section className="grid gap-4 md:grid-cols-2">
          <div className="rounded-3xl border border-line bg-surface p-5">
            <h2 className="mb-2 font-display text-[20px] font-medium tracking-[-0.015em]">Background</h2>
            {study.map((s: any, i) => <p key={i} className="text-[13.5px]">{s.degree} · {s.institution}</p>)}
            {work.map((w: any, i) => <p key={i} className="text-[13.5px] text-muted">{w.role} at {w.company}</p>)}
            <div className="mt-3 flex flex-wrap gap-1.5">{skills.slice(0, 18).map((s) => <span key={s} className="rounded-full bg-sunken px-2 py-0.5 text-[12px]">{s}</span>)}</div>
          </div>
          <div className="rounded-3xl border border-line bg-surface p-5">
            <h2 className="mb-2 font-display text-[20px] font-medium tracking-[-0.015em]">Where</h2>
            <div className="flex flex-wrap gap-1.5">
              {CITIES.map((c) => (
                <button key={c} onClick={() => setCities((cs) => cs.includes(c) ? cs.filter((x) => x !== c) : [...cs, c])}
                  className={cx('rounded-full border px-3 py-1 text-[13px]', cities.includes(c) ? 'border-olive bg-olive text-hero' : 'border-line hover:border-olive')}>{c}</button>
              ))}
            </div>
            <p className="mt-3 text-[12.5px] text-faint">Themes from your work: {themes.join(', ') || 'none yet'}</p>
          </div>
        </section>
        <section className="rounded-3xl border border-line bg-surface p-5">
          <h2 className="mb-3 font-display text-[20px] font-medium tracking-[-0.015em]">Three quick questions</h2>
          <div className="space-y-3">
            {parsed.questions.map((q) => (
              <label key={q.id} className="block">
                <span className="text-[13.5px] text-muted">{q.text}</span>
                <input className={cx(field, 'mt-1')} value={answers[q.id] ?? ''} onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })} />
              </label>
            ))}
          </div>
        </section>
        <div className="flex items-center justify-between">
          <button onClick={onBack} className="text-[14px] text-muted hover:text-ink">← back</button>
          <button onClick={confirm} disabled={busy} className="rounded-full bg-olive px-6 py-3 text-[15px] font-medium text-hero transition hover:bg-olive-deep disabled:opacity-40">
            {busy ? 'saving…' : 'Looks right, find founders'}
          </button>
        </div>
      </div>
    </>
  )
}

// --- 3. who -----------------------------------------------------------------------------------------------------
const CONTACT: Record<string, { text: string; dot: string }> = {
  verified: { text: 'Email verified', dot: 'bg-good' },
  published_named: { text: 'Email published', dot: 'bg-good' },
  published_for_applicants: { text: 'Asked to be emailed', dot: 'bg-good' },
  catch_all: { text: 'Email likely', dot: 'bg-warn' },
  pattern_supported: { text: 'Email likely', dot: 'bg-warn' },
  pattern_guess: { text: 'Email guessed', dot: 'bg-faint' },
  unknown: { text: 'Email unknown', dot: 'bg-faint' },
}

function Contact({ label }: { label: string }) {
  const c = CONTACT[label]
  if (!c) return null
  return <span className="inline-flex items-center gap-1.5 text-[12.5px] text-muted"><span aria-hidden className={cx('size-1.5 rounded-full', c.dot)} />{c.text}</span>
}

function Score({ n, big = false }: { n: number; big?: boolean }) {
  return (
    <span className={cx('ticket inline-flex shrink-0 items-baseline justify-center bg-lime-soft font-display font-medium tracking-[-0.03em] text-olive-deep', big ? 'px-5 py-2 text-[30px] [--notch:7px]' : 'w-[50px] py-1.5 text-[18px] [--notch:4px]')}>
      {n}{big ? <span className="ml-0.5 text-[13px] font-normal tracking-normal opacity-60">/100</span> : <span className="sr-only"> out of 100</span>}
    </span>
  )
}

function People({ go, onRedo }: { go: (r: string) => void; onRedo: () => void }) {
  const [people, setPeople] = useState<Ranked[] | null>(null)
  const [missing, setMissing] = useState(false)
  const [n, setN] = useState(12)
  useEffect(() => { api<{ people: Ranked[] }>('/people').then((r) => setPeople(r.people)).catch(() => setMissing(true)) }, [])
  const top = (people ?? []).slice(0, 3)
  const rest = (people ?? []).slice(3, n)
  const why = (p: Ranked) => p.reasons[0]?.reason ?? p.one_liner
  return (
    <div className="font-display">
      <Hero title={<>Founders who’d <em>get you.</em></>}
        sub={people ? `${people.length} founders, ranked by what you really share. Open one and ieys reads their product, then drafts a pitch.` : 'Ranked by what you really share.'} />

      {!people && !missing && <p className="text-center text-muted">Ranking founders…</p>}
      {missing && <p className="text-center text-muted">No profile yet. <a href="#home" className="text-ink underline underline-offset-4">Start with your CV</a> and your founders show up here.</p>}

      {top.length > 0 && (
        <ol className="grid gap-4 md:grid-cols-3">
          {top.map((p, i) => (
            <li key={p.person_id}>
              <button onClick={() => go(`write/${p.person_id}`)}
                className="group flex h-full w-full flex-col rounded-[26px] border border-line bg-surface p-5 text-left transition hover:-translate-y-0.5 hover:border-olive hover:shadow-[0_24px_50px_-30px_rgba(40,40,90,.5)]">
                <span className="flex items-start justify-between">
                  <Initials name={p.name} size={48} />
                  <Score n={p.score} big />
                </span>
                <span className="mt-4 text-[13px] text-faint">Match {i + 1}</span>
                <span className="mt-0.5 text-[20px] font-medium leading-tight tracking-[-0.015em]">{p.name}</span>
                <span className="text-[14px] text-muted">{p.role ? `${p.role}, ` : ''}{p.company}{p.city ? ` in ${p.city}` : ''}</span>
                <span className="mt-3 line-clamp-3 text-[14px] leading-relaxed text-ink/80">{why(p)}</span>
                <span className="mt-auto flex items-center justify-between pt-5">
                  <Contact label={p.contact.label} />
                  <span className="rounded-full bg-olive px-3.5 py-1.5 text-[13px] font-medium text-hero transition group-hover:bg-olive-deep">Write <span aria-hidden>→</span></span>
                </span>
              </button>
            </li>
          ))}
        </ol>
      )}

      {rest.length > 0 && (
        <>
          <h2 className="mb-3 mt-12 text-[22px] font-medium tracking-[-0.015em]">More founders</h2>
          <ol className="divide-y divide-line overflow-hidden rounded-[26px] border border-line bg-surface">
            {rest.map((p) => (
              <li key={p.person_id}>
                <button onClick={() => go(`write/${p.person_id}`)} className="group flex w-full items-center gap-3.5 px-4 py-3.5 text-left transition hover:bg-lime-soft/50 sm:px-5">
                  <Score n={p.score} />
                  <Initials name={p.name} size={36} className="hidden sm:inline-grid" />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[15px] font-medium">{p.name} <span className="font-normal text-muted">at {p.company}</span></span>
                    <span className="block truncate text-[13px] text-muted">{why(p)}</span>
                  </span>
                  <span className="hidden shrink-0 md:block"><Contact label={p.contact.label} /></span>
                  <span aria-hidden className="shrink-0 text-[18px] text-faint transition group-hover:translate-x-0.5 group-hover:text-olive">→</span>
                </button>
              </li>
            ))}
          </ol>
        </>
      )}

      <div className="mt-6 flex flex-wrap items-center justify-between gap-3 text-[14px]">
        <button onClick={onRedo} className="text-muted hover:text-ink">← Upload a new CV</button>
        {people && n < people.length && (
          <button onClick={() => setN(n + 12)} className="rounded-full border border-line bg-surface px-4 py-2 text-ink transition hover:border-olive">Show {Math.min(12, people.length - n)} more</button>
        )}
      </div>
    </div>
  )
}
