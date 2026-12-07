import { useEffect, useRef, useState, type ReactNode } from 'react'
import { api, profileSig, type Report } from '../api'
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

const ME_KEY = 'ieys.me.v1'
const enc = encodeURIComponent
export type Mail = { email: string; provider: string }
export const readMe = (): Mail | null => { try { return JSON.parse(localStorage.getItem(ME_KEY) || 'null') } catch { return null } }
export const PROVIDER_NAME: Record<string, string> = { google: 'Gmail', outlook: 'Outlook', office: 'Outlook', yahoo: 'Yahoo Mail' }

const mobileOs = (): 'android' | 'ios' | null => {
  const ua = navigator.userAgent
  if (/Android/i.test(ua)) return 'android'
  if (/iPhone|iPad|iPod/i.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)) return 'ios'
  return null
}

/** A compose window in the user's own mail, already filled in. Nothing is sent until they press Send there.
    On a phone the webmail compose links open the mobile site, which drops the draft, so they go to the app instead. */
export function composeUrl(m: Mail, to: string, subject: string, body: string) {
  const q = `to=${enc(to)}&subject=${enc(subject)}&body=${enc(body)}`
  const mailto = `mailto:${to}?subject=${enc(subject)}&body=${enc(body)}`
  const os = mobileOs()
  if (os && m.provider === 'google') {
    const web = `https://mail.google.com/mail/?view=cm&fs=1&to=${enc(to)}&su=${enc(subject)}&body=${enc(body)}`
    // Android: hand the mailto to the Gmail app; without Gmail installed, Chrome falls back to the web compose page
    if (os === 'android') return `intent:${to}?subject=${enc(subject)}&body=${enc(body)}#Intent;scheme=mailto;package=com.google.android.gm;S.browser_fallback_url=${enc(web)};end`
    return `googlegmail:///co?${q}`                       // iOS: the Gmail app's own compose link
  }
  if (os) return mailto                                    // other providers: the phone's mail app
  switch (m.provider) {
    case 'google': return `https://mail.google.com/mail/?view=cm&fs=1&authuser=${enc(m.email)}&to=${enc(to)}&su=${enc(subject)}&body=${enc(body)}`
    case 'outlook': return `https://outlook.live.com/mail/0/deeplink/compose?${q}`
    case 'office': return `https://outlook.office.com/mail/deeplink/compose?${q}`
    case 'yahoo': return `https://compose.mail.yahoo.com/?${q}`
    default: return mailto
  }
}

/** Web compose pages open in a new tab; app links (mailto, intent, googlegmail) must load in this one. */
export function openCompose(url: string) {
  if (/^https?:/.test(url)) { window.open(url, '_blank', 'noopener'); return }
  window.location.href = url
  if (url.startsWith('googlegmail:')) {
    // iOS without the Gmail app: nothing happens, so fall back to the default mail app after a moment
    const t = setTimeout(() => { if (document.visibilityState === 'visible') window.location.href = url.replace(/^googlegmail:\/\/\/co\?to=([^&]*)&/, 'mailto:$1?') }, 1500)
    document.addEventListener('visibilitychange', () => clearTimeout(t), { once: true })
  }
}

/* The brief and draft are kept in this browser too. Online, the server instance can change between two clicks and
   start with an empty workspace, so a revisit puts the saved draft back instead of researching and writing again. */
type Saved = { sig: string; brief: Brief | null; subject: string; body: string; claims: unknown[] }
const draftKey = (pid: number) => `ieys.draft.v1.${pid}`
function readSaved(pid: number): Saved | null {
  try {
    const v = JSON.parse(localStorage.getItem(draftKey(pid)) || 'null') as Saved | null
    return v && v.sig === profileSig() && v.subject ? v : null
  } catch { return null }
}
function writeSaved(pid: number, v: Omit<Saved, 'sig'>) {
  try { localStorage.setItem(draftKey(pid), JSON.stringify({ ...v, sig: profileSig() })) } catch { /* full or private: fine */ }
}

const host = (u: string) => { try { return new URL(u).hostname.replace(/^www\./, '') } catch { return u } }

export default function Write({ pid, go }: { pid: number; go: (r: string) => void }) {
  const [person, setPerson] = useState<any>(null)
  const [brief, setBrief] = useState<Brief | null>(null)
  const [draft, setDraft] = useState<any>(null)
  const [subject, setSubject] = useState('')
  const [body, setBody] = useState('')
  const [report, setReport] = useState<Report | null>(null)
  const [settings, setSettings] = useState<Settings | null>(null)
  const [to, setTo] = useState('')            // the founder, in the user's own draft
  const [me, setMe] = useState<Mail | null>(readMe)
  const [asking, setAsking] = useState(false)
  const [meInput, setMeInput] = useState(me?.email ?? '')
  const [sentStep, setSentStep] = useState<'idle' | 'opened' | 'logged'>('idle')
  const [more, setMore] = useState(false)
  const [tab, setTab] = useState<string>('angle')
  const [phase, setPhase] = useState('loading')
  const [secs, setSecs] = useState(0)          // a visible clock per phase, so a long wait does not look like a hang
  useEffect(() => { setSecs(0); if (phase === 'ready') return; const t = setInterval(() => setSecs((n) => n + 1), 1000); return () => clearInterval(t) }, [phase])
  const [msg, setMsg] = useState<{ ok: boolean; text: string; href?: string } | null>(null)
  const timer = useRef<number | undefined>(undefined)

  const loadDraft = (d: any) => { setDraft(d); setSubject(d.current.subject); setBody(d.current.body); setReport(d.current.report) }

  async function start(regenerate = false) {
    setMsg(null)
    const saved = regenerate ? null : readSaved(pid)
    if (saved) {           // show what they already have at once; the server catches up below
      setBrief(saved.brief); setSubject(saved.subject); setBody(saved.body)
    }
    const p = await api<any>(`/people/${pid}`)
    setPerson(p)
    setTo(p.contact?.compose_to ?? '')
    if (!regenerate && p.draft_id) {
      try {
        const d = await api(`/drafts/${p.draft_id}`)
        loadDraft(d)
        if (saved) { setSubject(saved.subject); setBody(saved.body) }     // keep unsaved edits from last time
        setBrief(saved?.brief ?? await api(`/research/${p.startup.id}`))
        setPhase('ready')
        return
      } catch { /* another instance answered; fall through to the saved copy */ }
    }
    if (saved) {
      const d = await api<any>('/drafts/restore', { method: 'POST', json: { person_id: pid, subject: saved.subject, body: saved.body, claims: saved.claims, brief: saved.brief } })
      setDraft(d); setReport(d.current.report)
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

  /** Run a call against the draft; if this server instance has never seen it, put it back and try once more. */
  async function onDraft<T>(call: (id: number) => Promise<T>): Promise<T> {
    try { return await call(draft.id) } catch (e: any) {
      if (e.status !== 404) throw e
      const d = await api<any>('/drafts/restore', { method: 'POST', json: { person_id: pid, subject, body, claims: draft.current.claims ?? [], brief } })
      setDraft(d)
      return call(d.id)
    }
  }

  useEffect(() => {        // keep the browser copy current
    if (phase === 'ready' && draft && subject) writeSaved(pid, { brief, subject, body, claims: draft.current.claims ?? [] })
  }, [phase, draft, brief, subject, body])

  useEffect(() => {
    start().catch((e) => { setMsg({ ok: false, text: e.message }); setPhase('ready') })
    api<Settings>('/settings').then(setSettings)
    setSentStep('idle')
  }, [pid])

  useEffect(() => {        // live checks while typing
    if (!draft) return
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => {
      onDraft((id) => api<Report>(`/drafts/${id}/validate`, { method: 'POST', json: { subject, body } })).then(setReport).catch(() => {})
    }, 350)
  }, [subject, body])

  const dirty = draft && (subject !== draft.current.subject || body !== draft.current.body)
  async function save() { loadDraft(await onDraft((id) => api(`/drafts/${id}`, { method: 'PUT', json: { subject, body } }))) }
  async function send() {
    setMsg(null)
    try {
      if (dirty) await save()
      const self = me?.email || settings?.my_addresses[0] || ''
      const r = await onDraft((id) => api<any>(`/drafts/${id}/send`, { method: 'POST', json: { to: self } }))
      const href = `/api/outbox/${String(r.eml_path).split(/[\\/]/).pop()}`
      setMsg(r.kind === 'test_sent' ? { ok: true, text: `Sent to ${r.to}. Check your inbox.` }
        : { ok: true, text: `Saved a .eml addressed to ${r.to}.${settings?.public ? '' : ' Turn on sending in Settings to email it to yourself.'}`, href })
    } catch (e: any) { setMsg({ ok: false, text: e.data?.report ? 'Fix the red checks first.' : e.message }) }
  }
  async function markSent() {
    await onDraft((id) => api(`/drafts/${id}/mark-sent`, { method: 'POST', json: { kind: 'marked_sent', detail: `sent from my own mail${me ? ` (${PROVIDER_NAME[me.provider] ?? 'mail app'})` : ''}${to ? ` to ${to}` : ''}` } }))
    setSentStep('logged')
  }

  /** Open the draft in the user's inbox. The first time, ask for their address and look up who hosts it. */
  async function openInbox(m: Mail | null = me) {
    if (!m) { setAsking(true); return }
    if (dirty) save().catch(() => {})
    openCompose(composeUrl(m, to, subject, body))
    setSentStep('opened')
  }
  async function saveMe() {
    const email = meInput.trim()
    if (!email) return
    const tab = mobileOs() ? null : window.open('', '_blank')   // opened inside the click so popup blockers allow it
    try {
      const r = await api<{ provider: string }>(`/mailhost?email=${enc(email)}`)
      const m = { email, provider: r.provider }
      try { localStorage.setItem(ME_KEY, JSON.stringify(m)) } catch {}
      setMe(m); setAsking(false)
      if (dirty) save().catch(() => {})
      const url = composeUrl(m, to, subject, body)
      if (tab && /^https?:/.test(url)) tab.location.href = url
      else { tab?.close(); openCompose(url) }
      setSentStep('opened')
    } catch (e: any) { tab?.close(); setMsg({ ok: false, text: e.message }) }
  }

  const snip = (id: string) => brief?.snippets.find((s) => s.id === id)
  const s = person?.startup
  const c = person?.contact
  const first = person?.person.name.split(' ')[0] ?? ''
  const score = person?.ranking?.score

  const tabs = brief ? ([
    ['angle', 'Your angle', I.spark, brief.brief.offers.length],
    ['signals', 'Signals', I.pulse, brief.brief.signals.length],
    ['problems', 'Hard problems', I.peak, brief.brief.challenges.length],
  ] as const).filter((t) => t[3] > 0) : []
  const shown = tabs.find((t) => t[0] === tab) ? tab : tabs[0]?.[0]

  return (
    <div className="mx-auto flex w-full max-w-[1240px] flex-col px-4 pb-28 pt-3 font-display lg:h-[calc(100dvh-64px)] lg:pb-4">
      {/* who */}
      <header className="flex shrink-0 items-center gap-3 md:gap-4">
        <button onClick={() => go('founders')} aria-label="All founders" title="All founders"
          className="grid size-10 shrink-0 place-items-center rounded-full border border-line text-[18px] text-muted transition hover:border-olive hover:text-ink">←</button>
        {person && (
          <>
            <Initials name={person.person.name} size={46} />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                <h1 className="text-[24px] font-medium leading-tight tracking-[-0.02em] md:text-[28px]">{person.person.name}</h1>
                <span className="text-[14px] text-muted">{person.person.role}{s?.name ? `, ${s.name}` : ''}{s?.city ? ` in ${s.city}` : ''}</span>
              </div>
              {s?.one_liner && <p className="truncate text-[13.5px] text-faint">{s.one_liner}</p>}
            </div>
            {score != null && (
              <span className="ticket hidden shrink-0 items-baseline bg-lime-soft px-4 py-1.5 text-[22px] font-medium tracking-[-0.03em] text-olive-deep [--notch:6px] sm:inline-flex">
                {Math.round(score)}<span className="ml-0.5 text-[11.5px] font-normal tracking-normal opacity-60">/100 match</span>
              </span>
            )}
          </>
        )}
      </header>

      {phase !== 'ready' && (
        <div className="grid flex-1 place-items-center py-20 text-center lg:py-0">
          <div>
            <Eyes size={110} className="mx-auto text-ink" />
            <p className="mt-5 text-[24px] font-medium tracking-[-0.015em]">{phase === 'researching' ? `Reading ${s?.name ?? 'their'} pages…` : phase === 'writing' ? 'Writing your pitch…' : 'Loading…'}</p>
            <p className="mt-1.5 text-[14px] text-muted">{phase === 'researching' ? 'Their site, product pages, YC listing and GitHub, politely.' : 'Checking every sentence against the research.'}</p>
            {phase !== 'loading' && <p className="mt-3 text-[13px] text-faint">
              <span className="tabular-nums">{secs}s</span> · step {phase === 'researching' ? 1 : 2} of 2 · {phase === 'researching' ? 'usually 10 to 25 seconds' : 'usually under 15 seconds'}
            </p>}
          </div>
        </div>
      )}

      {phase === 'ready' && (
        <div className="mt-4 grid min-h-0 flex-1 gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
          {/* research */}
          <section className="flex min-h-0 flex-col overflow-hidden rounded-[24px] border border-line bg-surface">
            {brief ? (
              <>
                <div className="shrink-0 space-y-3 border-b border-line p-5">
                  <div className="flex items-start gap-3">
                    <Icon>{I.box}</Icon>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[12.5px] text-faint">What they build</span>
                        <span className="inline-flex items-center gap-1 text-[12px] text-faint" title={brief.origin === 'model' ? `Brief written by ${brief.model}` : 'Brief from the template (no model)'}>
                          <span className="size-3.5">{I.link}</span>{brief.pages_read} sources
                        </span>
                      </div>
                      <p className="mt-0.5 line-clamp-3 text-[15px] leading-snug">{brief.brief.product}</p>
                    </div>
                  </div>
                  {brief.brief.customers && (
                    <div className="flex items-start gap-3">
                      <Icon>{I.users}</Icon>
                      <div className="min-w-0 flex-1">
                        <span className="text-[12.5px] text-faint">Who buys it</span>
                        <p className="mt-0.5 line-clamp-2 text-[13.5px] leading-snug text-muted">{brief.brief.customers}</p>
                      </div>
                    </div>
                  )}
                </div>
                {tabs.length > 0 && (
                  <div role="tablist" className="flex shrink-0 gap-1 overflow-x-auto border-b border-line px-3 py-2">
                    {tabs.map(([id, label, icon, n]) => (
                      <button key={id} role="tab" aria-selected={shown === id} onClick={() => setTab(id)}
                        className={cx('flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1.5 text-[13px] transition', shown === id ? 'bg-lime-soft text-olive-deep' : 'text-muted hover:text-ink')}>
                        <span className="size-4 shrink-0">{icon}</span><span>{label}</span>
                        <span className={cx('rounded-full px-1.5 text-[11px]', shown === id ? 'bg-hero/70' : 'bg-sunken')}>{n}</span>
                      </button>
                    ))}
                  </div>
                )}
                <div role="tabpanel" className="min-h-0 flex-1 overflow-y-auto p-3">
                  {shown === 'angle' && (
                    <ul className="space-y-2">
                      {brief.brief.offers.map((o, i) => {
                        const m = brief.mine.find((x) => x.id === o.my_fact)
                        return (
                          <li key={i} className="rounded-2xl bg-lime-soft/60 px-4 py-3">
                            <p className="text-[14.5px] font-medium leading-snug">{o.offer}</p>
                            <p className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[12.5px] text-muted">
                              <span className="size-3.5 text-olive">{I.check}</span>because
                              <span className="rounded-full bg-surface px-2 py-0.5 text-ink">{m?.phrasing ?? o.because.replace(/^because\s+/i, '')}</span>
                            </p>
                          </li>
                        )
                      })}
                    </ul>
                  )}
                  {shown === 'signals' && <Points items={brief.brief.signals} snip={snip} tone="them" />}
                  {shown === 'problems' && <Points items={brief.brief.challenges} snip={snip} tone="warn" />}
                  {brief.dropped.length > 0 && <p className="px-2 pt-3 text-[12px] text-faint">Left out {brief.dropped.length} point{brief.dropped.length > 1 ? 's' : ''} with no valid source.</p>}
                </div>
              </>
            ) : <p className="p-5 text-[14px] text-muted">No research yet.</p>}
          </section>

          {/* email */}
          <section className="flex min-h-[520px] flex-col overflow-hidden rounded-[24px] border border-line bg-surface shadow-[0_30px_60px_-45px_rgba(40,40,90,.55)] lg:min-h-0">
            <div className="flex shrink-0 items-center justify-between gap-2 border-b border-line px-5 py-2.5">
              <span className="flex items-center gap-2 text-[13px] text-muted"><span className="size-4">{I.mail}</span>Draft{draft ? `, version ${draft.current.rev}` : ''}</span>
              {report && (report.ok
                ? report.link?.level === 'thin'
                  ? <span title={report.link.why} className="inline-flex items-center gap-1 rounded-full bg-warn-soft px-2.5 py-0.5 text-[12px] text-warn">Sourced, but a thin link to you · {report.words} words</span>
                  : <span title={report.link?.why} className="inline-flex items-center gap-1 rounded-full bg-good-soft px-2.5 py-0.5 text-[12px] text-good"><span className="size-3.5">{I.check}</span>Sourced, {report.words} words</span>
                : <span className="rounded-full bg-bad-soft px-2.5 py-0.5 text-[12px] text-bad">{report.errors.length} to fix, {report.words} words</span>)}
            </div>
            <div className="shrink-0 px-5">
              <Row label="To">
                <div className="flex min-w-0 items-center gap-2">
                  <input value={to} onChange={(e) => setTo(e.target.value)} placeholder={c?.address ? `${first}'s address, e.g. ${c.address}` : `${first}'s address`}
                    className="min-w-0 flex-1 bg-transparent text-[14.5px] outline-none placeholder:text-faint" aria-label={`${first}'s email address`} />
                  {c?.label && c.label !== 'none' && (
                    <span className={cx('shrink-0 rounded-full px-2 py-0.5 text-[11.5px]', STATUS_TONE[c.status] ?? 'bg-sunken text-muted')}>
                      {({ verified: 'verified', published_named: 'published', catch_all: 'catch-all, unproven', pattern_supported: 'company pattern, unchecked', pattern_guess: 'a guess', unknown: 'unchecked', invalid: 'rejected' } as Record<string, string>)[c.label] ?? c.label}
                    </span>
                  )}
                </div>
              </Row>
              <Row label="Subject">
                <input value={subject} onChange={(e) => setSubject(e.target.value)} className="w-full bg-transparent text-[16px] font-medium leading-tight outline-none" />
              </Row>
            </div>
            <textarea value={body} onChange={(e) => setBody(e.target.value)} aria-label="Email body"
              className="min-h-[260px] flex-1 resize-none bg-transparent px-5 py-4 text-[15px] leading-[1.65] outline-none lg:min-h-0" />
            {report?.ok && report.link?.level === 'thin' && (
              <p className="shrink-0 border-t border-line bg-warn-soft/60 px-5 py-2 text-[12.5px] text-warn">
                {report.link.why[0].toUpperCase() + report.link.why.slice(1)}. Add a project closer to their work on your profile, or keep this one short and honest.
              </p>
            )}
            {report && (!report.ok || report.warnings.some((w) => w.code === 'unsupported')) && (
              <ul className="max-h-24 shrink-0 space-y-1 overflow-y-auto border-t border-line bg-warn-soft/50 px-5 py-2.5 text-[12.5px]">
                {report.errors.map((e, i) => <li key={i} className="text-bad">✕ {e.message}</li>)}
                {report.warnings.filter((w) => w.code === 'unsupported').map((w, i) => <li key={i} className="text-warn">! {w.message}</li>)}
              </ul>
            )}
            {msg && <p className={cx('shrink-0 border-t border-line px-5 py-2 text-[13px]', msg.ok ? 'bg-good-soft text-good' : 'bg-bad-soft text-bad')}>
              {msg.text}{msg.href && <> <a href={msg.href} download className="font-medium underline underline-offset-2">Download .eml</a></>}</p>}
            {draft && (
              <div className="fixed inset-x-0 bottom-0 z-40 shrink-0 border-t border-line bg-[color-mix(in_srgb,var(--surface)_92%,transparent)] pb-[env(safe-area-inset-bottom)] backdrop-blur lg:static lg:bg-surface lg:pb-0">
                <div className="mx-auto flex w-full items-center gap-2 px-3 py-2.5 sm:px-4" title="ieys never sends for you. This opens the draft in your own Gmail, Outlook or mail app.">
            {asking ? (
              <form className="flex min-w-0 flex-1 items-center gap-2" onSubmit={(e) => { e.preventDefault(); saveMe() }}>
                <input autoFocus type="email" required value={meInput} onChange={(e) => setMeInput(e.target.value)} placeholder="Your email, e.g. you@gmail.com"
                  className="h-11 min-w-0 flex-1 rounded-full border border-line bg-surface px-4 text-[16px] outline-none focus:border-olive sm:text-[14.5px]" aria-label="Your email address" />
                <button className="h-11 shrink-0 rounded-full bg-olive px-5 text-[14.5px] font-medium text-hero hover:bg-olive-deep">Open inbox <span aria-hidden>→</span></button>
                <button type="button" onClick={() => setAsking(false)} aria-label="Cancel" className="grid size-11 shrink-0 place-items-center rounded-full text-muted hover:bg-sunken hover:text-ink">✕</button>
              </form>
            ) : sentStep === 'opened' ? (
              <>
                <span className="min-w-0 flex-1 truncate text-[14.5px] text-muted">Sent it from {PROVIDER_NAME[me?.provider ?? ''] ?? 'your mail app'}?</span>
                <button onClick={markSent} className="h-11 shrink-0 rounded-full bg-olive px-5 text-[14.5px] font-medium text-hero hover:bg-olive-deep">Yes, log it</button>
                <button onClick={() => openInbox()} className="h-11 shrink-0 rounded-full border border-line px-4 text-[14.5px] text-ink hover:border-olive">Reopen</button>
              </>
            ) : sentStep === 'logged' ? (
              <>
                <span className="min-w-0 flex-1 truncate text-[14.5px] text-olive-deep">✓ Logged. ieys will remind you to follow up in 5 days.</span>
                <button onClick={() => go('founders')} className="h-11 shrink-0 rounded-full bg-olive px-5 text-[14.5px] font-medium text-hero hover:bg-olive-deep">Next founder <span aria-hidden>→</span></button>
              </>
            ) : (
              <>
                <button onClick={() => openInbox()} disabled={!report?.ok}
                  className="flex h-11 min-w-0 flex-1 items-center justify-center gap-2 rounded-full bg-olive px-5 text-[15px] font-medium text-hero transition hover:bg-olive-deep disabled:opacity-40 sm:flex-none">
                  <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden><rect x="3" y="5" width="18" height="14" rx="2.5" /><path d="m4 7 8 6 8-6" /></svg>
                  <span className="truncate">{me ? `Open in ${PROVIDER_NAME[me.provider] ?? 'my mail app'}` : 'Open in my inbox'}</span>
                </button>
                {dirty && <button onClick={save} className="hidden h-11 shrink-0 rounded-full border border-line px-4 text-[14px] hover:border-olive sm:block">Save edit</button>}
                <button onClick={() => navigator.clipboard?.writeText(`${subject}\n\n${body}`).then(() => setMsg({ ok: true, text: 'Copied subject and body.' }))}
                  className="h-11 shrink-0 rounded-full px-4 text-[14px] text-muted hover:bg-sunken hover:text-ink">Copy</button>
                <div className="relative shrink-0">
                  <button onClick={() => setMore(!more)} aria-expanded={more} aria-label="More actions" className="grid size-11 place-items-center rounded-full text-[18px] text-muted hover:bg-sunken hover:text-ink">⋯</button>
                  {more && (
                    <div className="absolute bottom-full right-0 mb-2 w-56 overflow-hidden rounded-2xl border border-line bg-surface p-1 text-[14px] shadow-[0_20px_40px_-20px_rgba(0,0,0,.4)]" onClick={() => setMore(false)}>
                      {dirty && <button onClick={save} className="block w-full rounded-xl px-3 py-2.5 text-left hover:bg-sunken sm:hidden">Save edit</button>}
                      <button onClick={send} disabled={!report?.ok} className="block w-full rounded-xl px-3 py-2.5 text-left hover:bg-sunken disabled:opacity-40">{settings?.send_mode === 'send' ? 'Send a test to me' : 'Download as .eml'}</button>
                      <button onClick={() => start(true).catch((e) => setMsg({ ok: false, text: e.message }))} className="block w-full rounded-xl px-3 py-2.5 text-left hover:bg-sunken">Research again</button>
                      <button onClick={markSent} className="block w-full rounded-xl px-3 py-2.5 text-left hover:bg-sunken">I already sent it</button>
                      {me && <button onClick={() => { setMeInput(me.email); setAsking(true) }} className="block w-full rounded-xl px-3 py-2.5 text-left text-muted hover:bg-sunken">Change my email ({me.email})</button>}
                    </div>
                  )}
                </div>
              </>
            )}
                </div>
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  )
}

/** Small line icons on a 24px grid, drawn with currentColor. */
const svg = (d: ReactNode) => <svg viewBox="0 0 24 24" className="size-full" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>{d}</svg>
const I = {
  box: svg(<><path d="M21 8 12 3 3 8v8l9 5 9-5z" /><path d="m3 8 9 5 9-5M12 13v8" /></>),
  users: svg(<><circle cx="9" cy="8" r="3.2" /><path d="M3.5 19c.8-3 3-4.5 5.5-4.5s4.7 1.5 5.5 4.5" /><path d="M16 5.5a3 3 0 0 1 0 5.6M17.5 14.8c1.5.6 2.5 2 3 4.2" /></>),
  pulse: svg(<path d="M3 12h4l2.5-6 5 12 2.5-6h4" />),
  peak: svg(<><path d="m3 19 6.5-11 4 6.5L16 11l5 8z" /><path d="m8 10.5 1.5 1.5 1.5-1.5" /></>),
  spark: svg(<path d="M12 3c.6 4.2 2.8 6.4 7 7-4.2.6-6.4 2.8-7 7-.6-4.2-2.8-6.4-7-7 4.2-.6 6.4-2.8 7-7z" />),
  link: svg(<><path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1" /><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1" /></>),
  check: svg(<path d="m5 12.5 4.5 4.5L19 7.5" />),
  mail: svg(<><rect x="3" y="5" width="18" height="14" rx="2.5" /><path d="m4 7 8 6 8-6" /></>),
}

function Icon({ children }: { children: ReactNode }) {
  return <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-xl bg-lime-soft p-1.5 text-olive-deep">{children}</span>
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex items-center gap-3 border-b border-line py-2.5">
      <span className="w-14 shrink-0 text-[13px] text-faint">{label}</span>
      <div className="min-w-0 flex-1">{children}</div>
    </label>
  )
}

function Points({ items, snip, tone }: { items: { point: string; source: string }[]; snip: (id: string) => Snip | undefined; tone: 'them' | 'warn' }) {
  const pill = tone === 'them' ? 'bg-them-soft text-them' : 'bg-warn-soft text-warn'
  const dot = tone === 'them' ? 'bg-them' : 'bg-warn'
  return (
    <ul className="divide-y divide-line">
      {items.map((it, i) => {
        const s = snip(it.source)
        return (
          <li key={i} className="flex gap-3 px-2 py-2.5 text-[14px] leading-snug">
            <span aria-hidden className={cx('mt-2 size-1.5 shrink-0 rounded-full', dot)} />
            <span className="min-w-0">
              {it.point}{' '}
              {s ? <a href={s.url} target="_blank" rel="noreferrer" title={s.text} className={cx('ml-0.5 inline-block whitespace-nowrap rounded-full px-2 py-px align-[1px] text-[11px] hover:underline', pill)}>{host(s.url)}</a>
                : <span className="text-[11.5px] text-faint">{it.source}</span>}
            </span>
          </li>
        )
      })}
    </ul>
  )
}
