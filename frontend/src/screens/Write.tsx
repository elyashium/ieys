import { useEffect, useRef, useState } from 'react'
import { api, type Report } from '../api'
import { Eyes } from '../brand'
import { cx } from '../ui'

type Snip = { id: string; url: string; kind: string; text: string }
type Brief = {
  origin: string; model: string; seconds: number; pages_read: number; notes: string[]; dropped: string[]; cached?: boolean
  brief: { product: string; customers: string; signals: { point: string; source: string }[]; challenges: { point: string; source: string }[]
    offers: { offer: string; for_challenge?: string; because: string; my_fact: string }[] }
  snippets: Snip[]; mine: { id: string; phrasing: string; url?: string }[]
}
type Settings = { send_mode: string; my_addresses: string[]; smtp_user: string; password_set: boolean; llm: boolean; model: string }

export default function Write({ pid, go }: { pid: number; go: (r: string) => void }) {
  const [person, setPerson] = useState<any>(null)
  const [brief, setBrief] = useState<Brief | null>(null)
  const [draft, setDraft] = useState<any>(null)
  const [subject, setSubject] = useState('')
  const [body, setBody] = useState('')
  const [report, setReport] = useState<Report | null>(null)
  const [settings, setSettings] = useState<Settings | null>(null)
  const [to, setTo] = useState('')
  const [phase, setPhase] = useState('loading')
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)
  const timer = useRef<number | undefined>(undefined)

  const loadDraft = (d: any) => { setDraft(d); setSubject(d.current.subject); setBody(d.current.body); setReport(d.current.report) }

  async function start(regenerate = false) {
    setMsg(null)
    const p = await api<any>(`/people/${pid}`)
    setPerson(p)
    if (p.draft_id && !regenerate) {
      loadDraft(await api(`/drafts/${p.draft_id}`))
      setBrief(await api(`/research/${p.startup.id}`))
      setPhase('ready')
      return
    }
    setPhase('researching')
    const b = await api<Brief>(`/research/${p.startup.id}${regenerate ? '?refresh=true' : ''}`)
    setBrief(b)
    setPhase('writing')
    loadDraft(await api('/drafts', { method: 'POST', json: { person_id: pid, pitch: true } }))
    setPhase('ready')
  }

  useEffect(() => {
    start().catch((e) => { setMsg({ ok: false, text: e.message }); setPhase('ready') })
    api<Settings>('/settings').then((s) => { setSettings(s); setTo(s.my_addresses[0] ?? '') })
  }, [pid])

  useEffect(() => {        // live checks while typing
    if (!draft) return
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => {
      api<Report>(`/drafts/${draft.id}/validate`, { method: 'POST', json: { subject, body } }).then(setReport)
    }, 350)
  }, [subject, body])

  const dirty = draft && (subject !== draft.current.subject || body !== draft.current.body)
  async function save() { loadDraft(await api(`/drafts/${draft.id}`, { method: 'PUT', json: { subject, body } })) }
  async function send() {
    setMsg(null)
    try {
      if (dirty) await save()
      const r = await api<any>(`/drafts/${draft.id}/send`, { method: 'POST', json: { to } })
      setMsg({ ok: true, text: r.kind === 'test_sent' ? `Sent to ${r.to}. Check your inbox.` : `Dry mode: saved a .eml for ${r.to}. Turn on sending in Settings.` })
    } catch (e: any) { setMsg({ ok: false, text: e.data?.report ? 'Fix the red checks first.' : e.message }) }
  }
  async function markSent() {
    await api(`/drafts/${draft.id}/mark-sent`, { method: 'POST', json: { kind: 'marked_sent', detail: 'sent from my own mail' } })
    setMsg({ ok: true, text: 'Logged. ieys will remind you to follow up in 5 days.' })
  }

  const snip = (id: string) => brief?.snippets.find((s) => s.id === id)
  const s = person?.startup

  return (
    <div className="mx-auto w-full max-w-[1120px] px-4 pb-24 pt-6">
      <button onClick={() => go('home')} className="mb-4 text-[14px] text-muted hover:text-ink">← all founders</button>
      {person && (
        <header className="mb-6">
          <h1 className="font-serif text-[38px] leading-tight md:text-[46px]">{person.person.name} <span className="text-muted">at {s.name}</span></h1>
          <p className="mt-1 text-[15px] text-muted">{person.person.role} · {s.one_liner}{s.city ? ` · ${s.city}` : ''}</p>
        </header>
      )}
      {phase !== 'ready' && (
        <div className="flex flex-col items-center rounded-3xl border border-line bg-surface py-16 text-center">
          <Eyes size={70} />
          <p className="mt-4 font-serif text-[24px]">{phase === 'researching' ? `Reading ${s?.name ?? 'their'} pages…` : phase === 'writing' ? 'Writing your pitch…' : 'Loading…'}</p>
          <p className="mt-1 text-[13px] text-faint">{phase === 'researching' ? 'their site, product pages, YC listing and GitHub, politely' : 'checking every sentence against the research'}</p>
        </div>
      )}
      {phase === 'ready' && (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
          {/* research */}
          <section className="space-y-4">
            {brief && (
              <div className="rounded-3xl border border-line bg-surface p-5">
                <div className="mb-3 flex items-baseline justify-between gap-2">
                  <h2 className="font-serif text-[24px]">What they're building</h2>
                  <span className="text-[11.5px] text-faint">{brief.origin === 'model' ? brief.model : 'no model'} · {brief.pages_read} sources</span>
                </div>
                <p className="text-[14.5px]">{brief.brief.product}</p>
                {brief.brief.customers && <p className="mt-1 text-[13.5px] text-muted">For: {brief.brief.customers}</p>}
                <Points title="Signals" items={brief.brief.signals} snip={snip} />
                <Points title="Hard problems" items={brief.brief.challenges} snip={snip} />
                {brief.brief.offers.length > 0 && (
                  <>
                    <h3 className="mb-1.5 mt-4 text-[12px] font-semibold uppercase tracking-wide text-faint">What you could offer</h3>
                    <ul className="space-y-2">
                      {brief.brief.offers.map((o, i) => (
                        <li key={i} className="rounded-xl bg-accent-soft px-3 py-2 text-[13.5px]">
                          <span className="font-medium">{o.offer}</span>
                          <span className="block text-[12.5px] text-muted">because {o.because.replace(/^becauses+/i, "")} <span className="text-faint">({brief.mine.find((m) => m.id === o.my_fact)?.phrasing ?? o.my_fact})</span></span>
                        </li>
                      ))}
                    </ul>
                  </>
                )}
                {brief.dropped.length > 0 && <p className="mt-3 text-[12px] text-faint">Dropped {brief.dropped.length} point(s) with no valid source.</p>}
              </div>
            )}
          </section>
          {/* email */}
          <section className="rounded-3xl border border-line bg-surface p-5">
            <div className="space-y-2.5">
              <label className="flex items-center gap-3 border-b border-line pb-2.5">
                <span className="w-16 text-[13px] text-faint">To</span>
                <input list="my-addresses" value={to} onChange={(e) => setTo(e.target.value)} placeholder="your own address (Settings)" className="flex-1 bg-transparent text-[14px] outline-none" />
                <datalist id="my-addresses">{settings?.my_addresses.map((a) => <option key={a} value={a} />)}</datalist>
              </label>
              <label className="flex items-center gap-3 border-b border-line pb-2.5">
                <span className="w-16 text-[13px] text-faint">Subject</span>
                <input value={subject} onChange={(e) => setSubject(e.target.value)} className="flex-1 bg-transparent text-[14px] font-medium outline-none" />
              </label>
              <textarea value={body} onChange={(e) => setBody(e.target.value)} rows={15} className="w-full resize-y bg-transparent text-[14.5px] leading-relaxed outline-none" />
            </div>
            {report && (
              <div className="mt-2 text-[12.5px]">
                {report.ok ? <span className="text-good">✓ {report.words} words · every claim has a source</span>
                  : <ul className="space-y-0.5 text-bad">{report.errors.map((e, i) => <li key={i}>✗ {e.message}</li>)}</ul>}
                {report.warnings.filter((w) => w.code === 'unsupported').map((w, i) => <p key={i} className="text-warn">! {w.message}</p>)}
              </div>
            )}
            {msg && <p className={cx('mt-3 rounded-xl px-3 py-2 text-[13px]', msg.ok ? 'bg-good-soft text-good' : 'bg-bad-soft text-bad')}>{msg.text}</p>}
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <button onClick={send} disabled={!report?.ok} className="rounded-xl bg-accent px-5 py-2.5 text-[14px] font-semibold text-accent-ink hover:opacity-90 disabled:opacity-40">
                {settings?.send_mode === 'send' ? 'Send to me' : 'Save as .eml'}
              </button>
              {dirty && <button onClick={save} className="rounded-xl border border-line px-4 py-2.5 text-[14px] hover:bg-sunken">Save edit</button>}
              <button onClick={() => start(true).catch((e) => setMsg({ ok: false, text: e.message }))} className="rounded-xl border border-line px-4 py-2.5 text-[14px] hover:bg-sunken">Research again</button>
              <button onClick={markSent} className="ml-auto text-[13px] text-muted underline underline-offset-2 hover:text-ink">I sent it myself</button>
            </div>
            <p className="mt-3 text-[12px] text-faint">ieys only sends to your own addresses. Send it to {person?.person.name.split(' ')[0]} yourself, then tap “I sent it myself”.</p>
          </section>
        </div>
      )}
    </div>
  )
}

function Points({ title, items, snip }: { title: string; items: { point: string; source: string }[]; snip: (id: string) => Snip | undefined }) {
  if (!items.length) return null
  return (
    <>
      <h3 className="mb-1.5 mt-4 text-[12px] font-semibold uppercase tracking-wide text-faint">{title}</h3>
      <ul className="space-y-1.5">
        {items.map((it, i) => {
          const s = snip(it.source)
          return (
            <li key={i} className="text-[13.5px]">
              {it.point}{' '}
              {s ? <a href={s.url} target="_blank" rel="noreferrer" title={s.text} className="text-[11.5px] text-faint underline underline-offset-2 hover:text-ink">{it.source} · {s.kind}</a>
                : <span className="text-[11.5px] text-faint">{it.source}</span>}
            </li>
          )
        })}
      </ul>
    </>
  )
}
