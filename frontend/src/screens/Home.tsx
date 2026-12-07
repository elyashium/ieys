import { useEffect, useMemo, useRef, useState } from 'react'
import { api, type Ranked } from '../api'
import { Eyes } from '../brand'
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

  if (landing) return <Landing online={ONLINE} hasProfile={hasProfile} onSettings={onSettings} start={<Intro bare onParsed={setConfirming} />} />
  return (
    <div className="mx-auto w-full max-w-[720px] px-4 pb-24">
      {view === 'home' && confirming && <Confirm parsed={confirming} onBack={() => setConfirming(null)} onDone={() => { onProfile(); setConfirming(null); go('founders') }} />}
      {view === 'founders' && <People go={go} onRedo={() => go('home')} />}
    </div>
  )
}

function Hero({ title, sub }: { title: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <div className="pb-8 pt-10 text-center md:pt-16">
      <div className="mb-6 flex justify-center text-ink"><Eyes size={84} /></div>
      <h1 className="font-serif text-[40px] leading-[1.05] tracking-tight md:text-[54px]">{title}</h1>
      {sub && <p className="mx-auto mt-4 max-w-[520px] text-[16px] leading-relaxed text-muted">{sub}</p>}
    </div>
  )
}

// --- 1. you -------------------------------------------------------------------------------------------------
function Intro({ onParsed, bare = false }: { onParsed: (p: Parsed) => void; bare?: boolean }) {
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

  return (
    <>
      {!bare && <Hero title={<>Who would hire you,<br />and what would you say?</>}
        sub="Give ieys your CV and your public work. It researches Indian startups, finds what you share with each founder, and drafts a pitch you'd actually send." />}
      <div className="rounded-3xl border border-line bg-surface p-4 shadow-[0_1px_0_var(--line),0_20px_60px_-30px_rgba(0,0,0,.25)] md:p-6">
        <button onClick={() => pick.current?.click()}
          onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); const f = e.dataTransfer.files[0]; if (f) setFile(f) }}
          className={cx('flex w-full flex-col items-center justify-center rounded-2xl border border-dashed px-4 py-7 transition', file ? 'border-ink bg-accent-soft' : 'border-line hover:border-ink hover:bg-sunken')}>
          <span className="text-[15px] font-medium">{file ? file.name : 'Drop your CV (PDF)'}</span>
          <span className="mt-1 text-[12.5px] text-faint">{file ? 'click to change' : (ONLINE ? 'or click to choose · private to this browser' : 'or click to choose · it stays on this machine')}</span>
        </button>
        <input ref={pick} type="file" accept="application/pdf" className="hidden" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        {!file && <textarea value={text} onChange={(e) => setText(e.target.value)} rows={3} placeholder="…or paste your CV text" className={cx(field, 'mt-3 resize-y')} />}
        <div className="mt-3 grid gap-2.5 md:grid-cols-2">
          <input className={field} placeholder="GitHub username" value={github} onChange={(e) => setGithub(e.target.value)} />
          <input className={field} placeholder="Portfolio or personal site" value={site} onChange={(e) => setSite(e.target.value)} />
        </div>
        <details className="mt-2.5 group">
          <summary className="cursor-pointer select-none text-[13px] text-muted hover:text-ink">Add LinkedIn (paste your About and Experience)</summary>
          <textarea value={linkedin} onChange={(e) => setLinkedin(e.target.value)} rows={4} className={cx(field, 'mt-2')}
            placeholder="ieys never opens LinkedIn (their terms forbid it). Paste the text, or upload LinkedIn's own 'Save to PDF' as your CV." />
        </details>
        {error && <p className="mt-3 rounded-lg bg-bad-soft px-3 py-2 text-[13px] text-bad">{error}</p>}
        <button disabled={!!busy || (!file && !text.trim())} onClick={read}
          className={cx('mt-4 w-full rounded-2xl py-3.5 text-[15px] font-semibold transition disabled:opacity-40', bare ? 'bg-olive text-hero hover:bg-olive-deep' : 'bg-accent text-accent-ink hover:opacity-90')}>
          {busy ? `${busy}…` : 'Read me'}
        </button>
      </div>
      {!bare && <div className="mt-5 flex flex-wrap justify-center gap-2 text-[12.5px] text-muted">
        {[ONLINE ? 'Free, no sign-up' : 'Free and local', 'Every claim has a source', 'Nothing sends without you'].map((t) => (
          <span key={t} className="rounded-full border border-line bg-surface px-3 py-1">✓ {t}</span>
        ))}
      </div>}
    </>
  )
}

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
      <Hero title={<>Here's what I read{name ? <>, <em>{String(name).split(' ')[0]}</em></> : ''}.</>}
        sub="Only what you keep here is ever used in an email. Fix your part in each project: a team project should say “worked on”." />
      <div className="space-y-4">
        <section className="rounded-3xl border border-line bg-surface p-5">
          <h2 className="mb-3 font-serif text-[24px]">Your work</h2>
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
            <h2 className="mb-2 font-serif text-[22px]">Background</h2>
            {study.map((s: any, i) => <p key={i} className="text-[13.5px]">{s.degree} · {s.institution}</p>)}
            {work.map((w: any, i) => <p key={i} className="text-[13.5px] text-muted">{w.role} at {w.company}</p>)}
            <div className="mt-3 flex flex-wrap gap-1.5">{skills.slice(0, 18).map((s) => <span key={s} className="rounded-full bg-sunken px-2 py-0.5 text-[12px]">{s}</span>)}</div>
          </div>
          <div className="rounded-3xl border border-line bg-surface p-5">
            <h2 className="mb-2 font-serif text-[22px]">Where</h2>
            <div className="flex flex-wrap gap-1.5">
              {CITIES.map((c) => (
                <button key={c} onClick={() => setCities((cs) => cs.includes(c) ? cs.filter((x) => x !== c) : [...cs, c])}
                  className={cx('rounded-full border px-3 py-1 text-[13px]', cities.includes(c) ? 'border-ink bg-accent text-accent-ink' : 'border-line')}>{c}</button>
              ))}
            </div>
            <p className="mt-3 text-[12.5px] text-faint">Themes from your work: {themes.join(', ') || 'none yet'}</p>
          </div>
        </section>
        <section className="rounded-3xl border border-line bg-surface p-5">
          <h2 className="mb-3 font-serif text-[22px]">Three quick questions</h2>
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
          <button onClick={confirm} disabled={busy} className="rounded-2xl bg-accent px-6 py-3 text-[15px] font-semibold text-accent-ink hover:opacity-90 disabled:opacity-40">
            {busy ? 'saving…' : 'Looks right, find founders'}
          </button>
        </div>
      </div>
    </>
  )
}

// --- 3. who -----------------------------------------------------------------------------------------------------
function People({ go, onRedo }: { go: (r: string) => void; onRedo: () => void }) {
  const [people, setPeople] = useState<Ranked[] | null>(null)
  const [missing, setMissing] = useState(false)
  const [n, setN] = useState(8)
  useEffect(() => { api<{ people: Ranked[] }>('/people').then((r) => setPeople(r.people)).catch(() => setMissing(true)) }, [])
  const contact: Record<string, string> = { verified: 'email verified', published_named: 'email published', catch_all: 'email likely', pattern_supported: 'email likely', pattern_guess: 'email guessed', unknown: 'email unknown' }
  return (
    <>
      <Hero title={<>Founders who'd <em>get</em> you.</>} sub="Ranked by what you really share. Open one: ieys researches their product and drafts a pitch." />
      <ol className="space-y-2.5">
        {(people ?? []).slice(0, n).map((p) => (
          <li key={p.person_id}>
            <button onClick={() => go(`write/${p.person_id}`)}
              className="group flex w-full items-center gap-4 rounded-2xl border border-line bg-surface px-4 py-3.5 text-left transition hover:-translate-y-px hover:border-ink hover:shadow-[0_10px_30px_-20px_rgba(0,0,0,.4)]">
              <span className="w-9 shrink-0 text-center font-serif text-[26px] leading-none text-faint group-hover:text-ink">{p.score}</span>
              <span className="min-w-0 flex-1">
                <span className="block text-[15px] font-medium">{p.name} <span className="font-normal text-muted">· {p.company}</span></span>
                <span className="block truncate text-[13px] text-muted">{p.reasons[0]?.reason ?? p.one_liner}</span>
              </span>
              <span className="hidden shrink-0 text-[12px] text-faint sm:block">{contact[p.contact.label] ?? ''}</span>
              <span className="shrink-0 text-[18px] text-faint transition group-hover:translate-x-0.5 group-hover:text-ink">→</span>
            </button>
          </li>
        ))}
      </ol>
      {!people && !missing && <p className="text-center text-muted">ranking…</p>}
      {missing && <p className="text-center text-muted">No profile yet. <a href="#home" className="text-ink underline underline-offset-2">Start with your CV</a> and your founders show up here.</p>}
      <div className="mt-5 flex items-center justify-between text-[13.5px]">
        <button onClick={onRedo} className="text-muted hover:text-ink">← upload a new CV</button>
        {people && n < people.length && <button onClick={() => setN(n + 8)} className="text-muted hover:text-ink">show more ({people.length - n})</button>}
      </div>
    </>
  )
}
