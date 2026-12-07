import { useEffect, useMemo, useState } from 'react'
import { api, type Ranked } from '../api'
import { Initials } from '../avatar'
import { cx, Spinner } from '../ui'

type Msg = {
  id: number; step: number; day: number; status: string; subject: string; body: string; draft_id: number | null
  sent_at: string | null; detail: string | null; eml: string | null; due_at: string | null; ok: boolean | null
  errors: { code: string; message: string }[]; warnings: number
}
type Member = {
  id: number; name: string; role: string; company: string; messages: Msg[]; stopped: string | null
  contact: { label: string; address?: string; compose_to?: string }; sendable: boolean
}
type Stats = { founders: number; written: number; to_review: number; approved: number; due_now: number; sent: number; exported: number; replied: number; stopped: number }
type Sending = { live: boolean; why_not: string; daily_limit?: number; sent_last_24h?: number }
type Campaign = { id: number; name: string; status: string; steps: number[]; created_at: string; stats: Stats; members: Member[]; sending: Sending }

const pill = 'rounded-full px-4 py-2 text-[13.5px] font-medium transition disabled:cursor-not-allowed disabled:opacity-50'
const primary = cx(pill, 'bg-olive text-hero hover:bg-olive-deep')
const secondary = cx(pill, 'border border-line bg-surface text-ink hover:border-olive')
const STEP_NAME = (i: number, n: number) => i === 0 ? 'First email' : i === n - 1 ? 'Last note' : `Follow-up ${i}`
const STATUS: Record<string, { text: string; cls: string }> = {
  pending: { text: 'to review', cls: 'bg-sunken text-muted' },
  approved: { text: 'approved', cls: 'bg-lime-soft text-olive-deep' },
  exported: { text: '.eml ready', cls: 'bg-warn-soft text-warn' },
  sent: { text: 'sent', cls: 'bg-good-soft text-good' },
  skipped: { text: 'skipped', cls: 'bg-sunken text-faint line-through' },
  stopped: { text: 'stopped', cls: 'bg-sunken text-faint' },
}
const SENDABLE = ['verified', 'published_named', 'published_for_applicants']

/** #campaigns: list and builder. #campaigns/12: one campaign's review queue. */
export default function Campaigns({ id, go }: { id?: number; go: (r: string) => void }) {
  return (
    <div className="mx-auto w-full max-w-[1040px] px-4 pb-24 font-display">
      {id ? <Detail id={id} go={go} /> : <List go={go} />}
    </div>
  )
}

function Hero({ title, sub }: { title: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <div className="pb-8 pt-10 text-center md:pt-14">
      <h1 className="text-[36px] font-medium leading-[1.05] tracking-[-0.03em] md:text-[50px] [&_em]:font-serif [&_em]:font-normal [&_em]:text-olive">{title}</h1>
      {sub && <p className="mx-auto mt-3 max-w-[580px] text-[15.5px] leading-relaxed text-muted">{sub}</p>}
    </div>
  )
}

function SendingNote({ s }: { s: Sending }) {
  return (
    <p className={cx('mx-auto mb-6 max-w-[680px] rounded-2xl px-4 py-3 text-center text-[13px] leading-relaxed', s.live ? 'bg-good-soft text-good' : 'bg-sunken text-muted')}>
      {s.live
        ? <>Sending to founders is <b>on</b>. Approved emails go out by SMTP to verified or published addresses only, up to {s.daily_limit} a day{s.sent_last_24h !== undefined && <> ({s.sent_last_24h} in the last 24 h)</>}.</>
        : <>Sending to founders is off{s.why_not && !/is off/i.test(s.why_not) ? ` (${s.why_not})` : ''}. Until you turn it on in Settings, due emails are saved as .eml files: send each from your inbox, then mark it sent so the follow-up clock starts.</>}
    </p>
  )
}

// --- list + builder -------------------------------------------------------------------------------------------
function List({ go }: { go: (r: string) => void }) {
  const [data, setData] = useState<{ campaigns: Omit<Campaign, 'members' | 'sending'>[]; sending: Sending } | null>(null)
  const [building, setBuilding] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    // fetch again whenever you come back to this list (another tab, the tracker, a campaign you just built)
    const load = () => api('/campaigns').then((d) => { setData(d); setError('') }).catch((e) => setError(e.message))
    load()
    const again = () => { if (document.visibilityState === 'visible') load() }
    window.addEventListener('focus', load); window.addEventListener('hashchange', load); document.addEventListener('visibilitychange', again)
    return () => { window.removeEventListener('focus', load); window.removeEventListener('hashchange', load); document.removeEventListener('visibilitychange', again) }
  }, [])
  return (
    <>
      <Hero title={<>Write to many, <em>one by one.</em></>}
        sub="Pick founders, let ieys write each first email and its follow-ups, review every one, then send on a schedule. A reply stops the rest." />
      {data && <SendingNote s={data.sending} />}
      {error && <p className="text-center text-bad">{error}</p>}
      {building ? <Builder onCancel={() => setBuilding(false)} onCreated={(id) => go(`campaigns/${id}`)} /> : (
        <>
          <div className="mb-4 flex justify-center"><button className={primary} onClick={() => setBuilding(true)}>New campaign</button></div>
          {data && !data.campaigns.length && <p className="text-center text-muted">No campaigns yet.</p>}
          <ul className="space-y-3">
            {data?.campaigns.map((c) => (
              <li key={c.id}>
                <button onClick={() => go(`campaigns/${c.id}`)} className="group flex w-full flex-wrap items-center gap-x-6 gap-y-2 rounded-[22px] border border-line bg-surface px-5 py-4 text-left transition hover:border-olive">
                  <span className="min-w-0 flex-1">
                    <span className="block text-[17px] font-medium">{c.name} {c.status !== 'active' && <span className="text-[13px] font-normal text-muted">· {c.status}</span>}</span>
                    <span className="block text-[13px] text-muted">{c.stats.founders} founders · day {c.steps.join(', ')}</span>
                  </span>
                  <Numbers s={c.stats} />
                  <span aria-hidden className="text-[18px] text-faint group-hover:text-olive">→</span>
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  )
}

function Numbers({ s }: { s: Stats }) {
  // an exported .eml is not a sent email: only what you sent (or marked sent) counts as sent
  const items: [string, number][] = [['to review', s.to_review], ['approved', s.approved],
    ...(s.exported ? [['.eml ready', s.exported] as [string, number]] : []), ['sent by you', s.sent], ['replied', s.replied]]
  return (
    <span className="flex gap-5 text-[12.5px] text-muted">
      {items.map(([l, n]) => <span key={l} className="text-center"><span className="block text-[18px] font-medium tabular-nums text-ink">{n}</span>{l}</span>)}
    </span>
  )
}

function Builder({ onCancel, onCreated }: { onCancel: () => void; onCreated: (id: number) => void }) {
  const [people, setPeople] = useState<Ranked[] | null>(null)
  const [picked, setPicked] = useState<Set<number>>(new Set())
  const [name, setName] = useState('first batch')
  const [steps, setSteps] = useState<number[]>([0, 4, 10])
  const [onlySendable, setOnlySendable] = useState(false)
  const [minScore, setMinScore] = useState(30)
  const [q, setQ] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => { api<{ people: Ranked[] }>('/people').then((r) => setPeople(r.people)).catch((e) => setError(e.message)) }, [])
  const shown = useMemo(() => (people ?? []).filter((p) => p.score >= minScore
    && (!onlySendable || SENDABLE.includes(p.contact.label))
    && (!q || `${p.name} ${p.company} ${p.themes.join(' ')} ${p.city ?? ''}`.toLowerCase().includes(q.toLowerCase()))), [people, minScore, onlySendable, q])
  const toggle = (id: number) => { const s = new Set(picked); s.has(id) ? s.delete(id) : s.add(id); setPicked(s) }
  // one founder per company by default: two cold emails to co-founders on the same day reads as spam
  const pickTop = (n: number) => {
    const seen = new Set<number>(), out = new Set<number>()
    for (const p of shown) { if (out.size >= n) break; if (!seen.has(p.startup_id)) { seen.add(p.startup_id); out.add(p.person_id) } }
    setPicked(out)
  }
  async function create() {
    setBusy(true); setError('')
    try {
      const c = await api<Campaign>('/campaigns', { method: 'POST', json: { name, person_ids: [...picked], steps } })
      onCreated(c.id)
    } catch (e: any) { setError(e.message); setBusy(false) }
  }
  const sameCompany = useMemo(() => {
    const by = new Map<number, number>()
    for (const p of people ?? []) if (picked.has(p.person_id)) by.set(p.startup_id, (by.get(p.startup_id) ?? 0) + 1)
    return [...by.values()].some((n) => n > 1)
  }, [picked, people])

  return (
    <section className="rounded-[26px] border border-line bg-surface p-5 md:p-7">
      <div className="grid gap-5 md:grid-cols-[1fr_auto]">
        <label className="block"><span className="mb-1 block text-[12.5px] text-muted">Name</span>
          <input value={name} onChange={(e) => setName(e.target.value)} className="w-full rounded-xl border border-line bg-surface px-3.5 py-2.5 text-[14px] outline-none focus:border-ink" /></label>
        <div><span className="mb-1 block text-[12.5px] text-muted">Schedule (days after the first email)</span>
          <div className="flex items-center gap-2">
            <span className="rounded-lg bg-sunken px-3 py-2 text-[13.5px]">day 0</span>
            {steps.slice(1).map((d, i) => (
              <input key={i} aria-label={`follow-up ${i + 1} day`} type="number" min={1} max={60} value={d}
                onChange={(e) => { const s = [...steps]; s[i + 1] = Math.max(1, Math.min(60, Number(e.target.value) || 1)); setSteps(s) }}
                className="w-16 rounded-lg border border-line bg-surface px-2 py-2 text-[13.5px]" />
            ))}
            {steps.length < 4 && <button className="text-[13px] text-muted hover:text-ink" onClick={() => setSteps([...steps, steps[steps.length - 1] + 5])}>+ step</button>}
            {steps.length > 1 && <button className="text-[13px] text-muted hover:text-ink" onClick={() => setSteps(steps.slice(0, -1))}>− step</button>}
          </div>
        </div>
      </div>

      <div className="mt-6 flex flex-wrap items-center gap-3 text-[13px]">
        <input placeholder="search name, company, theme, city" value={q} onChange={(e) => setQ(e.target.value)} className="min-w-[220px] flex-1 rounded-full border border-line bg-surface px-4 py-2 outline-none focus:border-ink" />
        <label className="flex items-center gap-2 text-muted">score ≥ <input type="range" min={0} max={60} value={minScore} onChange={(e) => setMinScore(Number(e.target.value))} /> <span className="w-6 tabular-nums text-ink">{minScore}</span></label>
        <label className="flex items-center gap-1.5 text-muted"><input type="checkbox" checked={onlySendable} onChange={(e) => setOnlySendable(e.target.checked)} /> verified or published email only</label>
        <button className="text-muted underline underline-offset-4 hover:text-ink" onClick={() => pickTop(10)}>top 10, one per company</button>
        {picked.size > 0 && <button className="text-muted hover:text-ink" onClick={() => setPicked(new Set())}>clear</button>}
      </div>

      <div className="mt-4 max-h-[420px] overflow-y-auto rounded-2xl border border-line">
        {!people && <p className="p-6 text-center text-muted">Ranking founders…</p>}
        {people && !shown.length && <p className="p-6 text-center text-muted">Nobody matches these filters.</p>}
        <ul className="divide-y divide-line">
          {shown.map((p) => (
            <li key={p.person_id}>
              <label className="flex cursor-pointer items-center gap-3 px-4 py-2.5 hover:bg-lime-soft/40">
                <input type="checkbox" checked={picked.has(p.person_id)} onChange={() => toggle(p.person_id)} />
                <Initials name={p.name} size={30} className="hidden sm:inline-grid" />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[14px] font-medium">{p.name} <span className="font-normal text-muted">at {p.company}</span></span>
                  <span className="block truncate text-[12.5px] text-muted">{p.reasons[0]?.reason ?? p.one_liner}</span>
                </span>
                <span className={cx('hidden shrink-0 text-[12px] md:block', SENDABLE.includes(p.contact.label) ? 'text-good' : 'text-faint')}>{p.contact.label.replace(/_/g, ' ')}</span>
                <span className="w-8 shrink-0 text-right font-medium tabular-nums">{p.score}</span>
              </label>
            </li>
          ))}
        </ul>
      </div>
      {sameCompany && <p className="mt-3 text-[13px] text-warn">You picked two people at the same company. They will compare notes; one is usually better.</p>}
      {error && <p className="mt-3 text-[13px] text-bad">{error}</p>}
      <div className="mt-5 flex flex-wrap items-center justify-end gap-3">
        <button className="text-[13.5px] text-muted hover:text-ink" onClick={onCancel}>Cancel</button>
        <button className={primary} disabled={!picked.size || busy || !name.trim()} onClick={create}>
          {busy ? <Spinner /> : `Create with ${picked.size} founder${picked.size === 1 ? '' : 's'}`}
        </button>
      </div>
    </section>
  )
}

// --- one campaign: write, review, send ---------------------------------------------------------------------------
function Detail({ id, go }: { id: number; go: (r: string) => void }) {
  const [c, setC] = useState<Campaign | null>(null)
  const [error, setError] = useState('')
  const [progress, setProgress] = useState<{ done: number; total: number; name: string } | null>(null)
  const [note, setNote] = useState('')
  const [open, setOpen] = useState<number | null>(null)
  const load = () => api<Campaign>(`/campaigns/${id}`).then(setC).catch((e) => setError(e.message))
  useEffect(() => { load() }, [id])
  if (error) return <p className="pt-16 text-center text-bad">{error}</p>
  if (!c) return <p className="pt-16 text-center text-muted">Loading…</p>

  const unwritten = c.members.filter((m) => !m.messages[0]?.draft_id && !m.stopped)
  async function writeAll() {
    setNote('')
    const todo = unwritten
    for (let i = 0; i < todo.length; i++) {
      setProgress({ done: i, total: todo.length, name: todo[i].name })
      try { await api(`/campaigns/${id}/members/${todo[i].id}/prepare`, { method: 'POST' }) }
      catch (e: any) { setNote(`${todo[i].name}: ${e.message}`) }
    }
    setProgress(null); load()
  }
  async function act(path: string, method = 'POST', json?: unknown) {
    setNote('')
    try {
      const r = await api<any>(path, { method, json })
      if (r?.approved !== undefined) setNote(`${r.approved} approved${r.held_back ? `, ${r.held_back} held back: fix their errors first` : ''}.`)
      if (r?.results) setNote(r.results.length ? r.results.map((x: any) => `${c!.members.find((m) => m.id === x.person_id)?.name}: ${x.result}${x.detail && x.result !== 'exported' ? ` (${x.detail})` : ''}`).join(' · ') : 'Nothing is due right now.')
      load()
    } catch (e: any) { setNote(e.message) }
  }

  return (
    <>
      <div className="pt-8"><button onClick={() => go('campaigns')} className="text-[13.5px] text-muted hover:text-ink">← Campaigns</button></div>
      <Hero title={c.name} sub={`${c.stats.founders} founders · first email, then follow-ups on day ${c.steps.slice(1).join(' and ') || '—'}${c.status !== 'active' ? ` · ${c.status}` : ''}`} />
      <SendingNote s={c.sending} />

      <div className="mb-6 flex flex-wrap items-center justify-center gap-2.5">
        {unwritten.length > 0 && <button className={primary} disabled={!!progress} onClick={writeAll}>{progress ? <><Spinner /> Writing {progress.done + 1} of {progress.total}: {progress.name}</> : `Write ${unwritten.length} email${unwritten.length > 1 ? 's' : ''}`}</button>}
        <button className={unwritten.length ? secondary : primary} disabled={!c.stats.to_review || !!progress} onClick={() => act(`/campaigns/${id}/approve`)}>Approve all that pass</button>
        <button className={secondary} disabled={c.status !== 'active' || !!progress} onClick={() => act(`/campaigns/${id}/send-due`)}>{c.sending.live ? 'Send what is due' : 'Export what is due'}</button>
        <button className="px-3 text-[13px] text-muted hover:text-ink" onClick={() => act(`/campaigns/${id}`, 'PATCH', { status: c.status === 'active' ? 'paused' : 'active' })}>{c.status === 'active' ? 'Pause' : 'Resume'}</button>
      </div>
      {note && <p className="mx-auto mb-5 max-w-[760px] text-center text-[13px] text-muted">{note}</p>}

      <div className="mb-6 flex justify-center"><Numbers s={c.stats} /></div>

      <ul className="space-y-3">
        {c.members.map((m) => (
          <li key={m.id} className="rounded-[22px] border border-line bg-surface">
            <div className="flex flex-wrap items-center gap-3 px-4 py-3.5 sm:px-5">
              <Initials name={m.name} size={34} className="hidden sm:inline-grid" />
              <button className="min-w-0 flex-1 text-left" onClick={() => setOpen(open === m.id ? null : m.id)} aria-expanded={open === m.id}>
                <span className="block truncate text-[15px] font-medium">{m.name} <span className="font-normal text-muted">at {m.company}</span></span>
                <span className={cx('block truncate text-[12.5px]', m.sendable ? 'text-good' : 'text-muted')}>
                  {m.stopped ? `stopped: ${m.stopped}` : m.sendable ? `${m.contact.compose_to}` : `${m.contact.label.replace(/_/g, ' ')}: send this one yourself`}
                </span>
              </button>
              <span className="flex flex-wrap gap-1.5">
                {m.messages.map((x) => <StepChip key={x.id} m={x} n={m.messages.length} />)}
              </span>
              <span aria-hidden className={cx('text-faint transition', open === m.id && 'rotate-90')}>›</span>
            </div>
            {open === m.id && <MemberBody c={c} m={m} go={go} reload={load} act={act} />}
          </li>
        ))}
      </ul>
    </>
  )
}

function StepChip({ m, n }: { m: Msg; n: number }) {
  const s = STATUS[m.status] ?? STATUS.pending
  const bad = m.status === 'pending' && m.ok === false && (m.body || m.draft_id)
  return (
    <span title={`${STEP_NAME(m.step, n)}, day ${m.day}${m.due_at ? `, due ${m.due_at.replace('T', ' ').slice(0, 16)}` : ''}`}
      className={cx('rounded-full px-2.5 py-1 text-[11.5px] font-medium', bad ? 'bg-bad-soft text-bad' : s.cls)}>
      d{m.day} · {!m.body && !m.draft_id ? 'not written' : bad ? 'needs a fix' : s.text}
    </span>
  )
}

function MemberBody({ c, m, go, reload, act }: { c: Campaign; m: Member; go: (r: string) => void; reload: () => void; act: (p: string, method?: string, json?: unknown) => Promise<void> }) {
  return (
    <div className="space-y-4 border-t border-line px-4 py-4 sm:px-5">
      {m.messages.map((x) => <MessageEditor key={x.id} x={x} n={m.messages.length} pid={m.id} go={go} reload={reload} />)}
      <div className="flex flex-wrap justify-end gap-2">
        <button className="px-3 text-[13px] text-muted hover:text-bad" onClick={() => act(`/campaigns/${c.id}/members/${m.id}/skip`)}>Skip this founder</button>
        <button className={secondary} onClick={() => act(`/campaigns/${c.id}/approve?person_id=${m.id}`)}>Approve {m.name.split(' ')[0]}</button>
      </div>
    </div>
  )
}

function MessageEditor({ x, n, pid, go, reload }: { x: Msg; n: number; pid: number; go: (r: string) => void; reload: () => void }) {
  const [subject, setSubject] = useState(x.subject)
  const [body, setBody] = useState(x.body)
  const [err, setErr] = useState('')
  useEffect(() => { setSubject(x.subject); setBody(x.body) }, [x.subject, x.body])
  const editable = x.step > 0 && !['sent', 'exported', 'stopped', 'skipped'].includes(x.status) && !!x.body
  const dirty = subject !== x.subject || body !== x.body
  const save = () => api(`/campaigns/messages/${x.id}`, { method: 'PUT', json: { subject, body } }).then(reload).catch((e) => setErr(e.message))
  const markSent = () => api(`/campaigns/messages/${x.id}/mark-sent`, { method: 'POST' }).then(reload).catch((e) => setErr(e.message))
  return (
    <div className="rounded-2xl bg-sunken/60 p-3.5">
      <div className="mb-2 flex flex-wrap items-center gap-2 text-[12.5px]">
        <span className="font-medium">{STEP_NAME(x.step, n)}</span>
        <span className="text-muted">day {x.day}</span>
        <StepChip m={x} n={n} />
        {x.due_at && <span className="text-muted">due {x.due_at.replace('T', ' ').slice(0, 16)}</span>}
        {x.sent_at && <span className="text-muted">sent {x.sent_at.replace('T', ' ').slice(0, 16)}</span>}
        <span className="ml-auto flex gap-3">
          {x.step === 0 && x.draft_id && <button className="text-olive underline underline-offset-4" onClick={() => go(`write/${pid}`)}>edit on founder page</button>}
          {x.eml && <a className="text-olive underline underline-offset-4" href={`/api/outbox/${x.eml}`}>.eml</a>}
          {x.status === 'exported' && <button className="text-olive underline underline-offset-4" onClick={markSent}>I sent it</button>}
        </span>
      </div>
      {!x.body && !x.draft_id ? <p className="text-[13px] text-faint">Not written yet.</p> : editable ? (
        <>
          <input value={subject} onChange={(e) => setSubject(e.target.value)} className="mb-2 w-full rounded-lg border border-line bg-surface px-3 py-1.5 text-[13.5px]" />
          <textarea value={body} onChange={(e) => setBody(e.target.value)} rows={Math.min(14, body.split('\n').length + 1)} className="w-full rounded-lg border border-line bg-surface px-3 py-2 font-mono text-[12.5px] leading-relaxed" />
          {dirty && <div className="mt-2 flex justify-end"><button className={secondary} onClick={save}>Save and re-check</button></div>}
        </>
      ) : (
        <>
          <p className="text-[13.5px] font-medium">{x.subject}</p>
          <pre className="mt-1 whitespace-pre-wrap font-sans text-[13px] leading-relaxed text-ink/85">{x.body}</pre>
        </>
      )}
      {x.errors.length > 0 && <ul className="mt-2 space-y-0.5 text-[12.5px] text-bad">{x.errors.map((e, i) => <li key={i}>✕ {e.message}</li>)}</ul>}
      {x.detail && <p className="mt-2 text-[12px] text-faint">{x.detail}</p>}
      {err && <p className="mt-2 text-[12.5px] text-bad">{err}</p>}
    </div>
  )
}
