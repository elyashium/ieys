import { Fragment, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api, CONTACT_LABEL, STATUS_LABEL } from '../api'
import { Initials } from '../avatar'
import { Eyes } from '../brand'
import { cx } from '../ui'
import { composeUrl, PROVIDER_NAME, readMe } from './Write'

/* The chat answers in plain text (the same text goes to SMS and WhatsApp). Here, a reply can also carry a card:
   the same facts as data, drawn as a match list, a founder, a draft, a research brief, your outreach or your profile. */
type Card = { type: string; [k: string]: any }
type Msg = { direction: 'in' | 'out'; text: string; card?: Card | null; at?: string }
type Channels = { allowed_senders_set: boolean; twilio: boolean; whatsapp_cloud: boolean; public_base_url: string }
type ChatReply = { replies: string[]; cards?: (Card | null)[]; chips?: string[] }
type Say = (t: string) => void

const TRY: { title: string; icon: ReactNode; items: [string, string][] }[] = [
  { title: 'Find', icon: <path d="M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4" />, items: [
    ['matches', 'Who to write to'], ['matches in Bengaluru', 'Only one city'], ['matches voice agents', 'By what they build'],
    ['who works on drones in Delhi?', 'In your own words']] },
  { title: 'Write', icon: <path d="M4 20h4L19 9l-4-4L4 16v4zM14 6l4 4" />, items: [
    ['research 1', 'What they build, what you could ship'], ['draft 1', 'A short, sourced email'], ['rewrite', 'Another version']] },
  { title: 'Track', icon: <path d="M4 19V5M4 19h16M8 15l3-4 3 2 5-6" />, items: [
    ['sent', 'You emailed them yourself'], ['status', 'Replies and follow-ups'], ['me', 'What ieys knows about you']] },
]

/* The bot writes WhatsApp-style text (the same words go to SMS): *bold*, bare links, "• " bullets, blank lines between
   paragraphs. On the web that becomes real paragraphs and lists, and a bold command becomes a button that sends it. */
const COMMAND = /^(matches|more|research|draft|rewrite|edit|send|sent|replied|bounced|status|me|help|yes|no|skip|reset|about)\b|^\d+$/i

function Inline({ text, say }: { text: string; say?: Say }) {
  const parts = text.split(/(\*[^*\n]+\*|https?:\/\/\S+)/g)
  return (
    <>
      {parts.map((p, i) => {
        if (p.startsWith('*') && p.endsWith('*') && p.length > 2) {
          const t = p.slice(1, -1)
          return say && COMMAND.test(t) && t.length < 32
            ? <button key={i} type="button" onClick={() => say(t)} className="mx-px rounded-md bg-lime-soft px-1.5 py-px font-medium text-olive-deep transition hover:bg-lime hover:text-hero">{t}</button>
            : <strong key={i} className="font-semibold">{t}</strong>
        }
        if (/^https?:\/\//.test(p)) {
          const url = p.replace(/[).,]+$/, '')
          return <Fragment key={i}><a href={url} target="_blank" rel="noreferrer" className="break-all underline decoration-faint underline-offset-2 hover:text-olive">{url.replace(/^https?:\/\/(www\.)?/, '')}</a>{p.slice(url.length)}</Fragment>
        }
        return <Fragment key={i}>{p}</Fragment>
      })}
    </>
  )
}

function Rich({ text, say }: { text: string; say?: Say }) {
  const blocks = text.trim().split(/\n{2,}/)
  return (
    <div className="space-y-2.5">
      {blocks.map((b, i) => {
        const lines = b.split('\n')
        const head = /^\*[^*]+\*:?$/.test(lines[0]) && lines.length > 1 ? lines.shift()! : null
        const items = lines.every((l) => /^\s*[•\-]\s/.test(l))
        return (
          <div key={i}>
            {head && <div className="mb-1 text-[11.5px] font-medium uppercase tracking-[0.08em] text-faint">{head.replace(/[*:]/g, '')}</div>}
            {items ? (
              <ul className="space-y-1">
                {lines.map((l, j) => {
                  const t = l.replace(/^\s*[•\-]\s/, '')
                  const [k, v] = t.includes(' · ') ? t.split(' · ', 2) : [t, '']
                  return (
                    <li key={j} className="flex gap-2.5">
                      <span aria-hidden className="mt-[9px] size-1 shrink-0 rounded-full bg-olive" />
                      <span><Inline text={k} say={say} />{v && <span className="text-muted"> · {v}</span>}</span>
                    </li>
                  )
                })}
              </ul>
            ) : <p className="whitespace-pre-wrap"><Inline text={lines.join('\n')} say={say} /></p>}
          </div>
        )
      })}
    </div>
  )
}

/** Brings a new reply in the way it would arrive: text word by word, a card rising into place. */
function Stream({ text, live, onDone, onGrow, children }: { text: string; live: boolean; onDone: () => void; onGrow: () => void; children: (t: string) => ReactNode }) {
  const words = useMemo(() => text.split(/(?<=\s)/), [text])
  const [n, setN] = useState(live ? 0 : words.length)
  useEffect(() => {
    if (!live) return
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) { setN(words.length); onDone(); return }
    const per = Math.max(1, Math.ceil(words.length / 60))      // long replies finish in about a second
    let k = 0
    const id = window.setInterval(() => {
      k = Math.min(words.length, k + per)
      setN(k)
      onGrow()
      if (k >= words.length) { window.clearInterval(id); onDone() }
    }, 18)
    return () => window.clearInterval(id)
  }, [live])
  let shown = words.slice(0, n).join('')
  if ((shown.match(/\*/g)?.length ?? 0) % 2) shown = shown.slice(0, shown.lastIndexOf('*'))   // never show half a bold
  return <>{children(shown)}</>
}

export default function Chat({ onProfile }: { onProfile: () => void }) {
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [chips, setChips] = useState<string[]>([])
  const [channels, setChannels] = useState<Channels | null>(null)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [cursor, setCursor] = useState(0)          // replies before this index are on screen; the one at it is streaming in
  const scroller = useRef<HTMLDivElement>(null)
  const file = useRef<HTMLInputElement>(null)
  const input = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    api<{ messages: Msg[]; channels: Channels; chips?: string[] }>('/chat').then((r) => {
      setChannels(r.channels)
      setChips(r.chips ?? [])
      if (r.messages.length) { setMsgs(r.messages); setCursor(r.messages.length) }
      else send('hi', true)
    })
  }, [])
  const loaded = useRef(false)
  useEffect(() => {      // jump to the latest message on first load, glide after that
    const el = scroller.current
    if (!el || !msgs.length) return
    el.scrollTo({ top: el.scrollHeight, behavior: loaded.current ? 'smooth' : 'auto' })
    loaded.current = true
  }, [msgs, busy])
  useEffect(() => {      // your own messages and SMS-only text never wait their turn
    let c = cursor
    while (c < msgs.length && (msgs[c].direction === 'in' || msgs[c].card?.type === 'sms_only')) c++
    if (c !== cursor) setCursor(c)
  }, [msgs, cursor])
  const follow = () => {  // keep the newest words in view while they stream, unless you scrolled up to read
    const el = scroller.current
    if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 160) el.scrollTop = el.scrollHeight
  }
  useEffect(() => {      // the composer grows with what you type, up to a limit
    const el = input.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`
  }, [text])

  const take = (r: ChatReply) => {
    setMsgs((m) => [...m, ...r.replies.map((x, i) => ({ direction: 'out' as const, text: x, card: r.cards?.[i] ?? null }))])
    if (r.chips) setChips(r.chips)
  }

  async function send(t: string, silent = false) {
    const body = t.trim()
    if (!body || busy) return
    if (!silent) setMsgs((m) => [...m, { direction: 'in', text: body }])
    setText('')
    setBusy(true)
    try {
      const r = await api<ChatReply>('/chat', { method: 'POST', json: { text: body } })
      take(r)
      if (r.replies.some((x) => x.startsWith('saved as profile'))) onProfile()
    } catch (e: any) {
      setMsgs((m) => [...m, { direction: 'out', text: `could not reach the server: ${e.message}` }])
    } finally { setBusy(false) }
  }

  async function sendPdf(f: File) {
    setMsgs((m) => [...m, { direction: 'in', text: `attached ${f.name}` }])
    setBusy(true)
    const fd = new FormData()
    fd.append('file', f)
    try { take(await api<ChatReply>('/chat/cv', { method: 'POST', body: fd })) } finally { setBusy(false) }
  }

  async function reset() {
    await api('/chat', { method: 'DELETE' })
    setMsgs([])
    setCursor(0)
    send('hi', true)
  }

  const shown = msgs.map((m, i) => ({ ...m, i })).filter((m) => m.card?.type !== 'sms_only' && (m.direction === 'in' || m.i <= cursor))
  const streaming = cursor < msgs.length
  const last = msgs[msgs.length - 1]
  const waitingOn = busy && last?.direction === 'in' && /^(draft|write|research|rewrite|brief)/i.test(last.text)
    ? 'reading their pages and writing…' : 'thinking…'

  return (
    <div className="grid w-full font-display md:h-[calc(100dvh-68px)] lg:grid-cols-[minmax(0,1fr)_320px]">
      {/* the whole window is the chat: phones get a full-screen messenger, larger screens a full-height pane */}
      <section className="fixed inset-0 z-40 flex h-[100dvh] flex-col overflow-hidden bg-hero md:static md:z-auto md:h-full md:min-h-0 md:bg-transparent">
        <header className="mx-auto flex w-full max-w-[820px] items-center gap-3 px-3 py-2.5 pt-[max(0.625rem,env(safe-area-inset-top))] md:px-6 md:pb-2 md:pt-1">
          <a href="#home" aria-label="Back to ieys" className="-ml-1 grid size-10 place-items-center rounded-full text-[20px] text-muted hover:bg-sunken hover:text-ink md:hidden">‹</a>
          <span className="relative grid size-11 shrink-0 place-items-center rounded-full bg-lime-soft text-olive-deep">
            <Eyes size={30} />
            <span aria-hidden className={cx('absolute bottom-0 right-0 size-3 rounded-full border-2 border-surface', busy ? 'bg-lime motion-safe:animate-pulse' : 'bg-good')} />
          </span>
          <div className="min-w-0 flex-1">
            <div className="text-[17px] font-medium leading-tight tracking-[-0.01em]">ieys</div>
            <div className="truncate text-[12.5px] text-muted" aria-live="polite">{busy ? waitingOn : 'Ask for founders, research, drafts or your follow-ups'}</div>
          </div>
          <button onClick={reset} title="Clear this conversation" className="rounded-full border border-line px-3.5 py-1.5 text-[13px] text-muted transition hover:border-olive hover:text-ink">Start over</button>
        </header>

        <div ref={scroller} className="thin-scroll min-h-0 flex-1 overflow-y-auto overscroll-contain px-3 pb-8 pt-4 [mask-image:linear-gradient(transparent,black_28px,black_calc(100%-36px),transparent)] md:px-6" aria-live="polite">
          <div className="mx-auto max-w-[760px] space-y-3">
            {shown.map((m, i) => {
              const grouped = i > 0 && shown[i - 1].direction === m.direction
              return m.direction === 'in' ? (
                <div key={i} className="rise flex justify-end">
                  <div className="max-w-[86%] whitespace-pre-wrap break-words rounded-[20px] rounded-br-md bg-olive px-4 py-2.5 text-[15px] leading-relaxed text-hero md:max-w-[72%] md:text-[14.5px]">{m.text}</div>
                </div>
              ) : (
                <div key={i} className="rise flex items-start gap-2.5">
                  <span aria-hidden className={cx('mt-0.5 hidden size-8 shrink-0 place-items-center rounded-full bg-lime-soft text-olive-deep sm:grid', grouped && 'invisible')}><Eyes size={20} follow={false} blink={false} /></span>
                  <Stream key={m.i} text={m.card?.type ? '' : m.text} live={m.i === cursor} onGrow={follow} onDone={() => setCursor((c) => Math.max(c, m.i + 1))}>
                    {(t) => m.card?.type
                      ? <div className="min-w-0 flex-1"><CardView card={m.card} text={m.text} say={send} busy={busy || streaming} /></div>
                      : <div className="max-w-[86%] break-words rounded-[20px] rounded-tl-md border border-line bg-surface px-4 py-3 text-[15px] leading-relaxed text-ink shadow-[0_8px_24px_-18px_rgba(40,40,90,.45)] md:max-w-[80%] md:text-[14.5px]"><Rich text={t} say={busy || streaming ? undefined : send} /></div>}
                  </Stream>
                </div>
              )
            })}
            {busy && (
              <div className="flex items-center gap-2.5" aria-label="ieys is working">
                <span aria-hidden className="hidden size-8 sm:block" />
                <div className="flex items-center gap-2 rounded-[20px] rounded-tl-md border border-line bg-surface px-4 py-3">
                  {[0, 1, 2].map((d) => <span key={d} className="size-1.5 rounded-full bg-olive motion-safe:animate-bounce" style={{ animationDelay: `${d * 140}ms` }} />)}
                  {waitingOn !== 'thinking…' && <span className="ml-1 text-[13px] text-muted">{waitingOn}</span>}
                </div>
              </div>
            )}
          </div>
        </div>

        <div className="pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-1 md:pb-5">
          {!!chips.length && (
            <div className="mx-auto mb-2.5 flex max-w-[820px] gap-1.5 overflow-x-auto px-3 [scrollbar-width:none] md:px-5 [&::-webkit-scrollbar]:hidden">
              {chips.map((q) => (
                <button key={q} onClick={() => send(q)} disabled={busy} className="shrink-0 rounded-full border border-lime/60 bg-lime-soft px-3.5 py-1.5 text-[13px] text-olive-deep transition hover:bg-lime hover:text-hero disabled:opacity-50">{q}</button>
              ))}
            </div>
          )}
          <form className="mx-auto flex max-w-[820px] items-end gap-2 px-3 md:px-6" onSubmit={(e) => { e.preventDefault(); send(text) }}>
            <input ref={file} type="file" accept="application/pdf" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) sendPdf(f); e.target.value = '' }} />
            <div className="flex min-h-14 flex-1 items-end rounded-[28px] border border-line bg-surface pl-2 shadow-[0_18px_50px_-30px_rgba(40,40,90,.45)] transition focus-within:border-olive focus-within:shadow-[0_0_0_4px_var(--lime-soft),0_18px_50px_-30px_rgba(40,40,90,.45)]">
              <button type="button" aria-label="Attach your CV (PDF)" title="Attach your CV (PDF)" onClick={() => file.current?.click()}
                className="grid size-11 shrink-0 place-items-center rounded-full text-muted hover:text-olive">
                <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M21 11.5l-8.6 8.6a5.5 5.5 0 01-7.8-7.8l9.2-9.2a3.7 3.7 0 015.2 5.2l-9.2 9.2a1.8 1.8 0 01-2.6-2.6l8.5-8.5" /></svg>
              </button>
              <textarea ref={input} value={text} onChange={(e) => setText(e.target.value)} rows={1} aria-label="Message"
                placeholder="Ask anything, like “founders in Delhi building agents”, or paste your CV"
                onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && window.matchMedia('(min-width: 768px)').matches) { e.preventDefault(); send(text) } }}
                className="max-h-40 min-h-11 flex-1 resize-none bg-transparent py-3.5 pr-4 text-[16px] leading-snug outline-none placeholder:text-faint focus-visible:outline-none md:text-[15px]" />
            </div>
            <button type="submit" disabled={busy || !text.trim()} aria-label="Send"
              className="grid size-14 shrink-0 place-items-center rounded-full bg-olive text-hero shadow-[0_12px_30px_-14px_var(--olive)] transition hover:bg-olive-deep disabled:opacity-40 disabled:shadow-none">
              <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 19V5M5 12l7-7 7 7" /></svg>
            </button>
          </form>
        </div>
      </section>

      <aside className="thin-scroll hidden min-h-0 flex-col gap-4 overflow-y-auto border-l border-line bg-surface/50 px-5 pb-5 pt-2 lg:flex">
        <div>
          <h2 className="text-[17px] font-medium tracking-[-0.01em]">Try asking</h2>
          <p className="mt-1 text-[13px] text-muted">Tap one, or type it your own way.</p>
          {TRY.map((g) => (
            <div key={g.title} className="mt-4">
              <div className="mb-1.5 flex items-center gap-1.5 text-[11.5px] font-medium uppercase tracking-[0.08em] text-faint">
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>{g.icon}</svg>{g.title}
              </div>
              <div className="space-y-0.5">
                {g.items.map(([cmd, hint]) => (
                  <button key={cmd} onClick={() => send(cmd)} disabled={busy}
                    title={hint} className="group flex w-full items-baseline justify-between gap-3 rounded-xl px-2.5 py-1.5 text-left transition hover:bg-lime-soft disabled:opacity-50">
                    <span className="min-w-0 truncate text-[13.5px] text-ink group-hover:text-olive-deep">{cmd}</span>
                    <span className="shrink-0 text-[11.5px] text-faint">{hint.length > 22 ? hint.split(',')[0] : hint}</span>
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
        <div className="rounded-[24px] bg-lime-soft p-5 text-olive-deep">
          <h2 className="text-[15px] font-medium">It never emails a founder</h2>
          <p className="mt-1.5 text-[13px] leading-relaxed">Drafts open in your own inbox. You press send, then tell it <em>sent</em> and it tracks the follow-up.</p>
        </div>
        <details className="group mt-auto border-t border-line pt-4 text-[13px] text-muted">
          <summary className="flex cursor-pointer list-none items-center justify-between gap-2 text-[15px] font-medium text-ink [&::-webkit-details-marker]:hidden">
            On your phone
            <span aria-hidden className="grid size-6 place-items-center rounded-full border border-line text-[13px] text-muted transition group-open:rotate-45">+</span>
          </summary>
          <p className="mt-2 leading-relaxed">The same bot answers on WhatsApp or SMS, only from your own number.</p>
          <div className="mt-3 space-y-2">
            <Channel name="Your number" on={!!channels?.allowed_senders_set} />
            <Channel name="Twilio (SMS, WhatsApp sandbox)" on={!!channels?.twilio} />
            <Channel name="WhatsApp Cloud API" on={!!channels?.whatsapp_cloud} />
          </div>
          <ol className="mt-3 list-decimal space-y-1 pl-4 leading-relaxed">
            <li>Put your number in <code>CHAT_ALLOWED_SENDERS</code>.</li>
            <li>Expose the app over https and set <code>PUBLIC_BASE_URL</code>.</li>
            <li>Twilio: point incoming messages at <code>{(channels?.public_base_url || 'https://…')}/webhooks/twilio</code>; or register <code>/webhooks/whatsapp</code> with Meta.</li>
          </ol>
        </details>
      </aside>
    </div>
  )
}

/* ---------- cards ---------- */

function CardView({ card, text, say, busy }: { card: Card; text: string; say: Say; busy: boolean }) {
  switch (card.type) {
    case 'help': return <Help c={card} text={text} say={say} busy={busy} />
    case 'matches': return <Matches c={card} say={say} busy={busy} />
    case 'founder': return <Founder c={card} say={say} busy={busy} />
    case 'draft': return <Draft c={card} say={say} busy={busy} />
    case 'brief': return <BriefCard c={card} say={say} busy={busy} />
    case 'status': return <Status c={card} />
    case 'me': return <Me c={card} />
    default: return null
  }
}

const HELP: [string, string, ReactNode][] = [
  ['matches', 'Who to write to', <path d="M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4" />],
  ['research 1', 'What they build', <path d="M4 5h11M4 10h16M4 15h9M4 20h13" />],
  ['draft 1', 'Write to them', <path d="M4 20h4L19 9l-4-4L4 16v4zM14 6l4 4" />],
  ['status', 'Your follow-ups', <path d="M4 19V5M4 19h16M8 15l3-4 3 2 5-6" />],
]
function Help({ c, text, say, busy }: { c: Card; text: string; say: Say; busy: boolean }) {
  const intro = text.split(/\n{2,}/)[0]
  return (
    <div className="max-w-[600px]">
      <div className="rounded-[20px] rounded-tl-md border border-line bg-surface px-4 py-3 text-[15px] leading-relaxed shadow-[0_8px_24px_-18px_rgba(40,40,90,.45)] md:text-[14.5px]">
        <p>{intro}</p>
        {!c.ready && <p className="mt-2 text-muted">To start, paste your CV below or attach the PDF with the clip.</p>}
      </div>
      {c.ready && (
        <>
          <div className="mt-2 grid grid-cols-2 gap-2">
            {HELP.map(([cmd, hint, icon]) => (
              <button key={cmd} onClick={() => say(cmd)} disabled={busy}
                className="group flex items-center gap-3 rounded-2xl border border-line bg-surface px-3.5 py-3 text-left transition hover:-translate-y-0.5 hover:border-olive disabled:opacity-60">
                <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-sunken text-ink transition group-hover:bg-lime-soft group-hover:text-olive-deep">
                  <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden>{icon}</svg>
                </span>
                <span className="min-w-0">
                  <span className="block truncate text-[14px] font-medium">{cmd}</span>
                  <span className="block truncate text-[12.5px] text-muted">{hint}</span>
                </span>
              </button>
            ))}
          </div>
          <p className="mt-2 px-1 text-[12.5px] text-faint">Or just ask in your own words.</p>
        </>
      )}
    </div>
  )
}

function Shell({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cx('max-w-[600px] overflow-hidden rounded-[22px] rounded-tl-md border border-line bg-surface shadow-[0_14px_40px_-28px_rgba(40,40,90,.55)]', className)}>{children}</div>
}
function Act({ children, onClick, href, primary, disabled }: { children: ReactNode; onClick?: () => void; href?: string; primary?: boolean; disabled?: boolean }) {
  const cls = cx('inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-[13px] font-medium transition disabled:opacity-50',
    primary ? 'bg-olive text-hero hover:bg-olive-deep' : 'border border-line text-ink hover:border-olive hover:text-olive-deep')
  return href
    ? <a href={href} className={cls} target={href.startsWith('http') ? '_blank' : undefined} rel="noreferrer">{children}</a>
    : <button onClick={onClick} disabled={disabled} className={cls}>{children}</button>
}
function Score({ n }: { n: number }) {
  return <span className="inline-flex shrink-0 items-baseline whitespace-nowrap rounded-full bg-lime-soft px-2.5 py-1 text-olive-deep"><b className="text-[14px] font-semibold tabular-nums">{n}</b><span className="text-[10.5px] opacity-70">/100</span></span>
}

function Matches({ c, say, busy }: { c: Card; say: Say; busy: boolean }) {
  const end = c.from + c.items.length - 1
  return (
    <Shell>
      <div className="flex items-baseline justify-between gap-3 border-b border-line px-4 py-3">
        <div className="text-[15px] font-medium">Founders{c.filter ? <span className="text-olive"> · {c.filter}</span> : null}</div>
        <div className="text-[12px] text-faint tabular-nums">{c.from}–{end} of {c.total}</div>
      </div>
      <ul className="divide-y divide-line">
        {c.items.map((it: any) => (
          <li key={it.person_id} className="flex items-center gap-3 px-4 py-3">
            <span className="w-5 shrink-0 text-right text-[12px] tabular-nums text-faint">{it.n}</span>
            <Initials name={it.name} size={36} />
            <div className="min-w-0 flex-1">
              <div className="truncate text-[14.5px] font-medium">{it.name}{it.drafted && <span className="ml-2 rounded-full bg-sunken px-2 py-0.5 text-[10.5px] font-normal text-muted">drafted</span>}</div>
              <div className="truncate text-[12.5px] text-muted">{it.role} · {it.company}{it.city ? ` · ${it.city}` : ''}</div>
              <div className="mt-0.5 line-clamp-1 text-[12.5px] text-faint">{it.why}</div>
            </div>
            <Score n={it.score} />
            <div className="hidden shrink-0 gap-1 sm:flex">
              <button onClick={() => say(`about ${it.n}`)} disabled={busy} className="rounded-full px-2.5 py-1 text-[12.5px] text-muted hover:bg-sunken hover:text-ink">Why</button>
              <button onClick={() => say(`draft ${it.n}`)} disabled={busy} className="rounded-full bg-lime-soft px-2.5 py-1 text-[12.5px] text-olive-deep hover:bg-lime hover:text-hero">Draft</button>
            </div>
          </li>
        ))}
      </ul>
      {c.more && <button onClick={() => say('more')} disabled={busy} className="w-full border-t border-line py-2.5 text-[13px] text-olive hover:bg-sunken">Show the next {Math.min(5, c.total - end)}</button>}
    </Shell>
  )
}

function Founder({ c, say, busy }: { c: Card; say: Say; busy: boolean }) {
  return (
    <Shell>
      <div className="flex items-start gap-3 px-4 pb-3 pt-4">
        <Initials name={c.name} size={44} />
        <div className="min-w-0 flex-1">
          <div className="text-[16px] font-medium leading-tight">{c.name}{c.n ? <span className="ml-1.5 text-[12px] font-normal text-faint">#{c.n}</span> : null}</div>
          <div className="text-[13px] text-muted">{c.role} at {c.company}{c.city ? ` · ${c.city}` : ''}{c.team_size ? ` · team of ${c.team_size}` : ''}</div>
          {c.one_liner && <div className="mt-1 text-[13px] text-ink/80">{c.one_liner}</div>}
        </div>
        <Score n={c.score} />
      </div>
      {!!c.reasons.length && (
        <div className="mx-4 rounded-2xl bg-sunken/60 px-3.5 py-2.5">
          <div className="mb-1 text-[11px] font-medium uppercase tracking-[0.08em] text-faint">What you share</div>
          <ul className="space-y-1">
            {c.reasons.map((r: any, i: number) => (
              <li key={i} className="flex gap-2 text-[13px] leading-snug"><span className="shrink-0 font-medium tabular-nums text-olive">+{r.points}</span><span>{r.reason}</span></li>
            ))}
          </ul>
        </div>
      )}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 pt-2.5 text-[12.5px] text-muted">
        <span className="inline-flex items-center gap-1.5"><span aria-hidden className={cx('size-1.5 rounded-full', ['verified', 'published_named'].includes(c.contact_label) ? 'bg-good' : 'bg-warn')} />{CONTACT_LABEL[c.contact_label] ?? c.contact_label}: {c.contact}</span>
        {!!c.unknowns.length && <span>Unknown: {c.unknowns.join(', ')}</span>}
      </div>
      <div className="flex flex-wrap gap-1.5 px-4 pb-4 pt-3">
        <Act primary onClick={() => say('draft')} disabled={busy}>{c.drafted ? 'Show draft' : 'Draft an email'}</Act>
        <Act onClick={() => say('research')} disabled={busy}>Research</Act>
        <Act href={`#write/${c.person_id}`}>Open page</Act>
        {c.source && <Act href={c.source}>Source ↗</Act>}
      </div>
    </Shell>
  )
}

function Draft({ c, say, busy }: { c: Card; say: Say; busy: boolean }) {
  const [copied, setCopied] = useState(false)
  const me = readMe()
  const inbox = me ? composeUrl(me, c.to, c.subject, c.body) : `mailto:${c.to}?subject=${encodeURIComponent(c.subject)}&body=${encodeURIComponent(c.body)}`
  const copy = async () => {
    try { await navigator.clipboard.writeText(`${c.subject}\n\n${c.body}`); setCopied(true); setTimeout(() => setCopied(false), 1600) } catch { /* no clipboard */ }
  }
  return (
    <Shell>
      <div className="flex items-center gap-2.5 border-b border-line px-4 py-3">
        <Initials name={c.name} size={30} />
        <div className="min-w-0 flex-1">
          <div className="truncate text-[14px] font-medium">Email to {c.name}</div>
          <div className="truncate text-[12px] text-muted">{c.company} · revision {c.revision}</div>
        </div>
        <span title={c.link?.why} className={cx('shrink-0 rounded-full px-2.5 py-1 text-[12px]', !c.ok ? 'bg-bad-soft text-bad' : c.link?.level === 'thin' ? 'bg-warn-soft text-warn' : 'bg-good-soft text-good')}>
          {!c.ok ? '✗ fix before sending' : c.link?.level === 'thin' ? `thin link to you · ${c.words} words` : `✓ sourced · ${c.words} words`}</span>
      </div>
      <dl className="divide-y divide-line text-[13.5px]">
        <div className="flex gap-3 px-4 py-2"><dt className="w-14 shrink-0 text-faint">To</dt><dd className="min-w-0 truncate">{c.to || <span className="text-faint">no address found; add it in your mail app</span>}</dd></div>
        <div className="flex gap-3 px-4 py-2"><dt className="w-14 shrink-0 text-faint">Subject</dt><dd className="min-w-0 font-medium">{c.subject}</dd></div>
      </dl>
      <div className="max-h-[300px] overflow-y-auto whitespace-pre-wrap border-t border-line px-4 py-3 text-[14px] leading-relaxed">{c.body}</div>
      {c.ok && c.link?.level === 'thin' && <p className="border-t border-line bg-warn-soft/60 px-4 py-2 text-[12.5px] text-warn">{c.link.why}.</p>}
      {(!!c.errors.length || !!c.warnings.length) && (
        <ul className="space-y-0.5 border-t border-line px-4 py-2.5 text-[12.5px]">
          {c.errors.map((e: string, i: number) => <li key={`e${i}`} className="text-bad">✗ {e}</li>)}
          {c.warnings.map((w: string, i: number) => <li key={`w${i}`} className="text-warn">! {w}</li>)}
        </ul>
      )}
      <div className="flex flex-wrap gap-1.5 border-t border-line px-4 py-3">
        <Act primary href={c.ok ? inbox : undefined} onClick={c.ok ? undefined : () => say('draft')} disabled={!c.ok}>Open in {me ? PROVIDER_NAME[me.provider] ?? 'my mail' : 'my mail'}</Act>
        <Act onClick={copy}>{copied ? 'Copied' : 'Copy'}</Act>
        <Act href={`#write/${c.person_id}`}>Edit</Act>
        <Act onClick={() => say('rewrite')} disabled={busy}>Rewrite</Act>
        <Act onClick={() => say('sent')} disabled={busy}>I sent it</Act>
      </div>
    </Shell>
  )
}

function BriefCard({ c, say, busy }: { c: Card; say: Say; busy: boolean }) {
  return (
    <Shell>
      <div className="border-b border-line px-4 py-3">
        <div className="flex items-baseline justify-between gap-3">
          <div className="text-[15px] font-medium">{c.company}</div>
          <div className="text-[11.5px] text-faint">{c.sources} source{c.sources === 1 ? '' : 's'} · {c.origin === 'model' ? 'model, cited' : 'template'}</div>
        </div>
        <p className="mt-1 text-[13.5px] leading-relaxed">{c.product}</p>
        {c.customers && <p className="mt-1 text-[12.5px] text-muted">Who pays: {c.customers}</p>}
      </div>
      {!!c.signals.length && <Points title="Signals" items={c.signals} />}
      {!!c.challenges.length && <Points title="Hard problems" items={c.challenges} />}
      {!!c.offers.length && (
        <div className="mx-4 my-3 rounded-2xl bg-lime-soft px-3.5 py-3 text-olive-deep">
          <div className="mb-1 text-[11px] font-medium uppercase tracking-[0.08em] opacity-70">What you could ship for them</div>
          <ul className="space-y-1.5">
            {c.offers.map((o: any, i: number) => <li key={i} className="text-[13.5px] leading-snug">{o.offer}{o.because && <div className="text-[12px] opacity-70">because you {o.because}</div>}</li>)}
          </ul>
        </div>
      )}
      <div className="flex flex-wrap gap-1.5 px-4 pb-4">
        <Act primary onClick={() => say('draft')} disabled={busy}>Draft to {c.name.split(' ')[0]}</Act>
        <Act href={`#write/${c.person_id}`}>Open page</Act>
      </div>
    </Shell>
  )
}
function Points({ title, items }: { title: string; items: { point: string; url: string }[] }) {
  return (
    <div className="px-4 pt-3">
      <div className="mb-1 text-[11px] font-medium uppercase tracking-[0.08em] text-faint">{title}</div>
      <ul className="space-y-1">
        {items.map((x, i) => (
          <li key={i} className="flex gap-2 text-[13px] leading-snug">
            <span aria-hidden className="mt-[7px] size-1 shrink-0 rounded-full bg-olive" />
            <span>{x.point}{x.url && <a href={x.url} target="_blank" rel="noreferrer" className="ml-1 text-faint underline-offset-2 hover:text-olive hover:underline">source</a>}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function Status({ c }: { c: Card }) {
  const tiles: [string, number][] = [['Contacted', c.stats.founders_contacted], ['Replied', c.stats.replied], ['Follow up', c.stats.follow_up_due], ['Drafts', c.stats.drafts]]
  return (
    <Shell>
      <div className="grid grid-cols-4 divide-x divide-line border-b border-line">
        {tiles.map(([k, v]) => <div key={k} className="px-3 py-3 text-center"><div className="text-[20px] font-medium tabular-nums">{v}</div><div className="text-[11.5px] text-muted">{k}</div></div>)}
      </div>
      {c.rows.length ? (
        <ul className="divide-y divide-line">
          {c.rows.map((r: any) => (
            <li key={r.person_id} className="flex items-center gap-3 px-4 py-2.5">
              <Initials name={r.name} size={28} />
              <a href={`#write/${r.person_id}`} className="min-w-0 flex-1 truncate text-[13.5px] hover:underline">{r.name} <span className="text-muted">· {r.company}</span></a>
              <span className={cx('shrink-0 rounded-full px-2.5 py-0.5 text-[11.5px]', r.status === 'follow_up_due' ? 'bg-warn-soft text-warn' : r.status === 'replied' ? 'bg-good-soft text-good' : 'bg-sunken text-muted')}>{STATUS_LABEL[r.status] ?? r.status}</span>
            </li>
          ))}
        </ul>
      ) : <p className="px-4 py-3 text-[13px] text-muted">Nothing yet. Draft to someone and it shows up here.</p>}
      <div className="border-t border-line px-4 py-2.5"><a href="#tracker" className="text-[13px] text-olive hover:underline">Open the tracker →</a></div>
    </Shell>
  )
}

function Me({ c }: { c: Card }) {
  return (
    <Shell>
      <div className="border-b border-line px-4 py-3 text-[15px] font-medium">What ieys knows about you <span className="text-[12px] font-normal text-faint">· profile v{c.version}</span></div>
      <div className="space-y-3 px-4 py-3">
        {c.groups.map((g: any) => (
          <div key={g.label}>
            <div className="mb-1 text-[11px] font-medium uppercase tracking-[0.08em] text-faint">{g.label}</div>
            {g.label === 'skills'
              ? <div className="flex flex-wrap gap-1">{g.items.map((t: string) => <span key={t} className="rounded-full bg-sunken px-2.5 py-0.5 text-[12.5px]">{t}</span>)}</div>
              : <ul className="space-y-0.5 text-[13px] leading-snug">{g.items.map((t: string, i: number) => <li key={i}>{t}</li>)}</ul>}
            {g.more > 0 && <div className="mt-0.5 text-[12px] text-faint">+{g.more} more</div>}
          </div>
        ))}
      </div>
      <p className="border-t border-line px-4 py-2.5 text-[12.5px] text-muted">Only facts you confirmed. Paste a new CV to replace them.</p>
    </Shell>
  )
}

function Channel({ name, on }: { name: string; on: boolean }) {
  return (
    <div className="flex items-center justify-between gap-2 text-[13px]">
      <span className="text-ink">{name}</span>
      <span className={cx('inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[12px]', on ? 'bg-good-soft text-good' : 'bg-sunken text-muted')}>
        <span aria-hidden className={cx('size-1.5 rounded-full', on ? 'bg-good' : 'bg-faint')} />{on ? 'on' : 'off'}
      </span>
    </div>
  )
}
