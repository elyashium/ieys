import { useEffect, useRef, useState, type ReactNode } from 'react'
import { api, type Report } from '../api'
import { Initials, STATUS_TONE } from '../avatar'
import { Eyes } from '../brand'
import { cx } from '../ui'

type Snip = { id: string; url: string; kind: string; text: string }
type Brief = {
  origin: string; model: string; seconds: number; pages_read: number; notes: string[]; dropped: string[]; cached?: boolean
  brief: { product: string; customers: string; signals: { point: string; source: string }[]; challenges: { point: string; source: string }[]
    offers: { offer: string; for_challenge?: string; because: string; my_fact: string }[] }
  snippets: Snip[]; mine: { id: string; phrasing: string; url?: string }[]
}
type Settings = { send_mode: string; my_addresses: string[]; smtp_user: string; password_set: boolean; llm: boolean; model: string; public?: boolean }

const host = (u: string) => { try { return new URL(u).hostname.replace(/^www\./, '') } catch { return u } }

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
  const [msg, setMsg] = useState<{ ok: boolean; text: string; href?: string } | null>(null)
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
      const href = `/api/outbox/${String(r.eml_path).split(/[\\/]/).pop()}`
      setMsg(r.kind === 'test_sent' ? { ok: true, text: `Sent to ${r.to}. Check your inbox.` }
        : { ok: true, text: `Saved a .eml addressed to ${r.to}.${settings?.public ? '' : ' Turn on sending in Settings to email it to yourself.'}`, href })
    } catch (e: any) { setMsg({ ok: false, text: e.data?.report ? 'Fix the red checks first.' : e.message }) }
  }
  async function markSent() {
    await api(`/drafts/${draft.id}/mark-sent`, { method: 'POST', json: { kind: 'marked_sent', detail: 'sent from my own mail' } })
    setMsg({ ok: true, text: 'Logged. ieys will remind you to follow up in 5 days.' })
  }

  const snip = (id: string) => brief?.snippets.find((s) => s.id === id)
  const s = person?.startup
  const c = person?.contact
  const first = person?.person.name.split(' ')[0] ?? ''
  const score = person?.ranking?.score

  return (
    <div className="mx-auto w-full max-w-[1160px] px-4 pb-28 pt-6">
      <button onClick={() => go('founders')} className="mb-5 inline-flex items-center gap-1.5 rounded-full px-2 py-1 text-[13.5px] text-muted hover:bg-sunken hover:text-ink">← all founders</button>
      {person && (
        <header className="mb-7 flex items-start gap-4">
          <Initials name={person.person.name} size={60} className="mt-1" />
          <div className="min-w-0">
            <h1 className="font-serif text-[36px] leading-[1.05] md:text-[46px]">{person.person.name}</h1>
            <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-[12.5px]">
              <span className="rounded-full bg-them-soft px-2.5 py-0.5 font-medium text-them">{person.person.role}</span>
              <span className="rounded-full border border-line bg-surface px-2.5 py-0.5 font-medium">{s.name}</span>
              {s.city && <span className="rounded-full border border-line px-2.5 py-0.5 text-muted">{s.city}</span>}
              {score != null && <span className="rounded-full bg-accent-soft px-2.5 py-0.5 font-semibold">match {Math.round(score)}/100</span>}
            </div>
            {s.one_liner && <p className="mt-2.5 max-w-[68ch] text-[15px] text-muted">{s.one_liner}</p>}
          </div>
        </header>
      )}

      {phase !== 'ready' && (
        <div className="flex flex-col items-center rounded-3xl border border-dashed border-line bg-surface py-16 text-center">
          <Eyes size={70} />
          <p className="mt-4 font-serif text-[26px]">{phase === 'researching' ? `Reading ${s?.name ?? 'their'} pages…` : phase === 'writing' ? 'Writing your pitch…' : 'Loading…'}</p>
          <p className="mt-1 text-[13px] text-faint">{phase === 'researching' ? 'their site, product pages, YC listing and GitHub, politely' : 'checking every sentence against the research'}</p>
        </div>
      )}

      {phase === 'ready' && (
        <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.12fr)]">
          {/* research */}
          <section className="min-w-0 space-y-4">
            {brief && (
              <>
                <div className="rounded-2xl border border-line bg-surface p-5">
                  <div className="mb-3 flex items-center justify-between gap-2">
                    <Label tone="ink">What they're building</Label>
                    <span className="rounded-full bg-sunken px-2 py-0.5 text-[11px] text-faint">{brief.origin === 'model' ? brief.model : 'no model'} · {brief.pages_read} sources</span>
                  </div>
                  <p className="text-[16px] leading-snug">{brief.brief.product}</p>
                  {brief.brief.customers && (
                    <p className="mt-2.5 text-[13px] text-muted"><span className="mr-1.5 rounded bg-sunken px-1.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-faint">for</span>{brief.brief.customers}</p>
                  )}
                </div>

                {(brief.brief.signals.length > 0 || brief.brief.challenges.length > 0) && (
                  <div className="rounded-2xl border border-line bg-surface p-5">
                    <Points title="Signals" tone="them" items={brief.brief.signals} snip={snip} />
                    <Points title="Hard problems" tone="warn" items={brief.brief.challenges} snip={snip} />
                  </div>
                )}

                {brief.brief.offers.length > 0 && (
                  <div className="rounded-2xl border border-[color-mix(in_srgb,var(--marker)_45%,transparent)] bg-accent-soft/60 p-5">
                    <Label tone="ink">What you could take on</Label>
                    <ul className="mt-3 space-y-2.5">
                      {brief.brief.offers.map((o, i) => {
                        const m = brief.mine.find((x) => x.id === o.my_fact)
                        return (
                          <li key={i} className="rounded-xl bg-surface/80 px-3.5 py-2.5 shadow-[0_1px_0_var(--line)]">
                            <div className="text-[14px] font-medium leading-snug">{o.offer}</div>
                            <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[12px] text-muted">
                              <span>because</span>
                              <span className="rounded-full bg-plum-soft px-2 py-0.5 text-plum">{m?.phrasing ?? o.because.replace(/^because\s+/i, '')}</span>
                            </div>
                          </li>
                        )
                      })}
                    </ul>
                  </div>
                )}
                {brief.dropped.length > 0 && <p className="px-1 text-[12px] text-faint">Dropped {brief.dropped.length} point(s) that had no valid source.</p>}
              </>
            )}
          </section>

          {/* email */}
          <section className="min-w-0 lg:sticky lg:top-4">
            <div className="overflow-hidden rounded-2xl border border-line bg-surface shadow-[0_18px_40px_-28px_rgb(0_0_0/0.35)]">
              <div className="flex items-center justify-between gap-2 border-b border-line bg-sunken/60 px-5 py-2.5">
                <span className="text-[12px] font-semibold uppercase tracking-wide text-faint">Draft{draft ? ` · rev ${draft.current.rev}` : ''}</span>
                {report && (report.ok
                  ? <span className="rounded-full bg-good-soft px-2.5 py-0.5 text-[11.5px] font-medium text-good">✓ every claim sourced · {report.words} words</span>
                  : <span className="rounded-full bg-bad-soft px-2.5 py-0.5 text-[11.5px] font-medium text-bad">{report.errors.length} to fix · {report.words} words</span>)}
              </div>
              <div className="px-5">
                <Row label="To">
                  <input list="my-addresses" value={to} onChange={(e) => setTo(e.target.value)} placeholder="your own address (Settings)" className="w-full bg-transparent text-[14px] outline-none placeholder:text-faint" />
                  <datalist id="my-addresses">{settings?.my_addresses.map((a) => <option key={a} value={a} />)}</datalist>
                </Row>
                {c && (
                  <div className="-mt-px flex flex-wrap items-center gap-1.5 border-b border-line py-2 pl-[68px] text-[12px] text-muted">
                    <span>{first}'s address</span>
                    <span className="font-mono text-[11.5px]">{c.address}</span>
                    <span className={cx('rounded-full px-2 py-0.5 text-[11px] font-medium', STATUS_TONE[c.status] ?? 'bg-sunken text-muted')}>{(c.label ?? c.status ?? '').replace('_', '-')}</span>
                  </div>
                )}
                <Row label="Subject">
                  <input value={subject} onChange={(e) => setSubject(e.target.value)} className="w-full bg-transparent font-serif text-[20px] leading-tight outline-none" />
                </Row>
                <textarea value={body} onChange={(e) => setBody(e.target.value)} rows={14}
                  className="block w-full resize-y bg-transparent py-4 text-[15px] leading-[1.7] outline-none" />
              </div>
              {report && (!report.ok || report.warnings.some((w) => w.code === 'unsupported')) && (
                <ul className="space-y-1 border-t border-line bg-bad-soft/40 px-5 py-3 text-[12.5px]">
                  {report.errors.map((e, i) => <li key={i} className="text-bad">✕ {e.message}</li>)}
                  {report.warnings.filter((w) => w.code === 'unsupported').map((w, i) => <li key={i} className="text-warn">! {w.message}</li>)}
                </ul>
              )}
            </div>
            {msg && <p className={cx('mt-3 rounded-xl px-3.5 py-2.5 text-[13px]', msg.ok ? 'bg-good-soft text-good' : 'bg-bad-soft text-bad')}>
              {msg.text}{msg.href && <> <a href={msg.href} download className="font-semibold underline underline-offset-2">Download .eml</a></>}</p>}
            <p className="mt-3 px-1 text-[12px] text-faint">ieys only sends to your own addresses. Send it to {first} from your own inbox, then press “I sent it myself”.</p>
          </section>
        </div>
      )}

      {phase === 'ready' && draft && (
        <div className="fixed inset-x-0 bottom-0 z-40 border-t border-line bg-[color-mix(in_srgb,var(--bg)_88%,transparent)] backdrop-blur">
          <div className="mx-auto flex w-full max-w-[1160px] flex-wrap items-center gap-2 px-4 py-3">
            <button onClick={send} disabled={!report?.ok} className="rounded-xl bg-ink px-5 py-2.5 text-[14px] font-semibold text-bg hover:opacity-90 disabled:opacity-40">
              {settings?.send_mode === 'send' ? 'Send to me' : 'Save as .eml'}
            </button>
            {dirty && <button onClick={save} className="rounded-xl border border-line bg-surface px-4 py-2.5 text-[14px] hover:border-faint">Save edit</button>}
            <button onClick={() => navigator.clipboard?.writeText(`${subject}\n\n${body}`).then(() => setMsg({ ok: true, text: 'Copied subject and body.' }))} className="rounded-xl px-3 py-2.5 text-[14px] text-muted hover:bg-sunken hover:text-ink">Copy</button>
            <button onClick={() => start(true).catch((e) => setMsg({ ok: false, text: e.message }))} className="rounded-xl px-3 py-2.5 text-[14px] text-muted hover:bg-sunken hover:text-ink">Research again</button>
            <button onClick={markSent} className="ml-auto rounded-xl border border-good/40 bg-good-soft px-4 py-2.5 text-[14px] font-medium text-good hover:opacity-90">I sent it myself</button>
          </div>
        </div>
      )}
    </div>
  )
}

function Label({ children, tone }: { children: ReactNode; tone: 'ink' | 'them' | 'warn' }) {
  const dot = tone === 'them' ? 'bg-them' : tone === 'warn' ? 'bg-warn' : 'bg-marker'
  return <h3 className="flex items-center gap-2 text-[12px] font-semibold uppercase tracking-[0.08em] text-muted"><span className={cx('size-2 rounded-full', dot)} />{children}</h3>
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex items-center gap-3 border-b border-line py-3">
      <span className="w-14 shrink-0 text-[12.5px] text-faint">{label}</span>
      <div className="min-w-0 flex-1">{children}</div>
    </label>
  )
}

function Points({ title, tone, items, snip }: { title: string; tone: 'them' | 'warn'; items: { point: string; source: string }[]; snip: (id: string) => Snip | undefined }) {
  if (!items.length) return null
  const rule = tone === 'them' ? 'border-them/50' : 'border-warn/50'
  const pill = tone === 'them' ? 'bg-them-soft text-them' : 'bg-warn-soft text-warn'
  return (
    <div className="mb-4 last:mb-0">
      <Label tone={tone}>{title}</Label>
      <ul className="mt-2.5 space-y-2">
        {items.map((it, i) => {
          const s = snip(it.source)
          return (
            <li key={i} className={cx('border-l-2 pl-3 text-[13.5px] leading-snug', rule)}>
              {it.point}{' '}
              {s ? <a href={s.url} target="_blank" rel="noreferrer" title={s.text} className={cx('ml-0.5 inline-block whitespace-nowrap rounded px-1.5 py-px align-[1px] text-[10.5px] font-medium hover:underline', pill)}>{host(s.url)}</a>
                : <span className="text-[11px] text-faint">{it.source}</span>}
            </li>
          )
        })}
      </ul>
    </div>
  )
}
