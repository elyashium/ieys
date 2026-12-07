import { Fragment, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { Eyes } from '../brand'
import { cx } from '../ui'

type Msg = { direction: 'in' | 'out'; text: string; at?: string }
type Channels = { allowed_senders_set: boolean; twilio: boolean; whatsapp_cloud: boolean; public_base_url: string }

const QUICK = ['matches', 'more', 'draft 1', 'send', 'sent', 'status', 'help']

/** WhatsApp-style text: *bold*, bare links, line breaks. Nothing else is interpreted. */
function Rich({ text }: { text: string }) {
  const parts = text.split(/(\*[^*\n]+\*|https?:\/\/\S+)/g)
  return (
    <>
      {parts.map((p, i) => p.startsWith('*') && p.endsWith('*') && p.length > 2
        ? <strong key={i}>{p.slice(1, -1)}</strong>
        : /^https?:\/\//.test(p)
          ? <Fragment key={i}><a href={p.replace(/[).,]+$/, '')} target="_blank" rel="noreferrer" className="break-all underline decoration-faint underline-offset-2">{p.replace(/[).,]+$/, '')}</a>{p.match(/[).,]+$/)?.[0]}</Fragment>
          : <Fragment key={i}>{p}</Fragment>)}
    </>
  )
}

export default function Chat({ onProfile }: { onProfile: () => void }) {
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [channels, setChannels] = useState<Channels | null>(null)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const end = useRef<HTMLDivElement>(null)
  const file = useRef<HTMLInputElement>(null)

  useEffect(() => {
    api<{ messages: Msg[]; channels: Channels }>('/chat').then((r) => {
      setChannels(r.channels)
      if (r.messages.length) setMsgs(r.messages)
      else send('hi', true)
    })
  }, [])
  const loaded = useRef(false)
  useEffect(() => {      // jump to the latest message on first load, glide after that
    if (!msgs.length) return
    end.current?.scrollIntoView({ behavior: loaded.current ? 'smooth' : 'auto', block: 'end' })
    loaded.current = true
  }, [msgs, busy])

  async function send(t: string, silent = false) {
    const body = t.trim()
    if (!body || busy) return
    if (!silent) setMsgs((m) => [...m, { direction: 'in', text: body }])
    setText('')
    setBusy(true)
    try {
      const r = await api<{ replies: string[] }>('/chat', { method: 'POST', json: { text: body } })
      setMsgs((m) => [...m, ...r.replies.map((x) => ({ direction: 'out' as const, text: x }))])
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
    try {
      const r = await api<{ replies: string[] }>('/chat/cv', { method: 'POST', body: fd })
      setMsgs((m) => [...m, ...r.replies.map((x) => ({ direction: 'out' as const, text: x }))])
    } finally { setBusy(false) }
  }

  async function reset() {
    await api('/chat', { method: 'DELETE' })
    setMsgs([])
    send('hi', true)
  }

  return (
    <div className="mx-auto grid w-full max-w-[1180px] gap-4 px-0 font-display md:h-[calc(100dvh-68px)] md:px-4 md:pb-4 md:pt-3 lg:grid-cols-[minmax(0,1fr)_300px]">
      {/* phones: a full-screen messenger; from md up: one screen tall, only the messages scroll */}
      <section className="fixed inset-0 z-40 flex h-[100dvh] flex-col overflow-hidden bg-surface md:static md:z-auto md:h-full md:min-h-0 md:rounded-[28px] md:border md:border-line md:shadow-[0_30px_80px_-50px_rgba(40,40,90,.5)]">
        <header className="flex items-center gap-3 border-b border-line px-3 py-2.5 pt-[max(0.625rem,env(safe-area-inset-top))] md:px-5 md:py-3">
          <a href="#home" aria-label="Back to ieys" className="-ml-1 grid size-10 place-items-center rounded-full text-[20px] text-muted hover:bg-sunken hover:text-ink md:hidden">‹</a>
          <span className="relative grid size-11 shrink-0 place-items-center rounded-full bg-lime-soft text-olive-deep">
            <Eyes size={30} />
            <span aria-hidden className={cx('absolute bottom-0 right-0 size-3 rounded-full border-2 border-surface', busy ? 'bg-lime motion-safe:animate-pulse' : 'bg-good')} />
          </span>
          <div className="min-w-0 flex-1">
            <div className="text-[17px] font-medium leading-tight tracking-[-0.01em]">ieys</div>
            <div className="truncate text-[12.5px] text-muted" aria-live="polite">{busy ? 'typing…' : 'Paste your CV, then ask for matches'}</div>
          </div>
          <button onClick={reset} className="rounded-full border border-line px-3.5 py-1.5 text-[13px] text-muted transition hover:border-olive hover:text-ink">Start over</button>
        </header>

        <div className="min-h-0 flex-1 space-y-3 overflow-y-auto overscroll-contain bg-[linear-gradient(var(--hero),var(--sky))] px-3 py-5 md:px-6" aria-live="polite">
          {msgs.map((m, i) => (
            <div key={i} className={cx('rise flex', m.direction === 'in' ? 'justify-end' : 'items-end justify-start gap-2')}>
              {m.direction === 'out' && <span aria-hidden className="mb-0.5 hidden size-7 shrink-0 place-items-center rounded-full bg-lime-soft text-olive-deep sm:grid"><Eyes size={18} follow={false} blink={false} /></span>}
              <div className={cx('max-w-[86%] whitespace-pre-wrap break-words px-4 py-2.5 text-[15px] leading-relaxed md:max-w-[72%] md:text-[14.5px]',
                m.direction === 'in' ? 'rounded-[20px] rounded-br-md bg-olive text-hero' : 'rounded-[20px] rounded-bl-md border border-line bg-surface text-ink shadow-[0_8px_24px_-18px_rgba(40,40,90,.45)]')}>
                <Rich text={m.text} />
              </div>
            </div>
          ))}
          {busy && (
            <div className="flex items-end gap-2" aria-label="ieys is typing">
              <span aria-hidden className="hidden size-7 sm:block" />
              <div className="flex gap-1 rounded-[20px] rounded-bl-md border border-line bg-surface px-4 py-3.5">
                {[0, 1, 2].map((d) => <span key={d} className="size-1.5 rounded-full bg-olive motion-safe:animate-bounce" style={{ animationDelay: `${d * 140}ms` }} />)}
              </div>
            </div>
          )}
          <div ref={end} />
        </div>

        <div className="border-t border-line bg-surface pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-2.5">
          <div className="mb-2.5 flex gap-1.5 overflow-x-auto px-3 [mask-image:linear-gradient(to_right,black_88%,transparent)] [scrollbar-width:none] md:px-5 [&::-webkit-scrollbar]:hidden">
            {QUICK.map((q) => (
              <button key={q} onClick={() => send(q)} disabled={busy} className="shrink-0 rounded-full bg-lime-soft px-3.5 py-1.5 text-[13px] text-olive-deep transition hover:bg-lime hover:text-hero disabled:opacity-50">{q}</button>
            ))}
            <span className="w-6 shrink-0" aria-hidden />
          </div>
          <form className="flex items-end gap-2 px-3 md:px-5" onSubmit={(e) => { e.preventDefault(); send(text) }}>
            <input ref={file} type="file" accept="application/pdf" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) sendPdf(f); e.target.value = '' }} />
            <div className="flex min-h-12 flex-1 items-end rounded-[24px] border border-line bg-hero pl-1.5 transition focus-within:border-olive">
              <button type="button" aria-label="Attach your CV (PDF)" title="Attach your CV (PDF)" onClick={() => file.current?.click()}
                className="grid size-11 shrink-0 place-items-center rounded-full text-muted hover:text-olive">
                <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M21 11.5l-8.6 8.6a5.5 5.5 0 01-7.8-7.8l9.2-9.2a3.7 3.7 0 015.2 5.2l-9.2 9.2a1.8 1.8 0 01-2.6-2.6l8.5-8.5" /></svg>
              </button>
              <textarea value={text} onChange={(e) => setText(e.target.value)} rows={1} placeholder="Message ieys, or paste your CV" aria-label="Message"
                onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && window.matchMedia('(min-width: 768px)').matches) { e.preventDefault(); send(text) } }}
                className="max-h-36 min-h-11 flex-1 resize-none bg-transparent py-3 pr-4 text-[16px] leading-snug outline-none placeholder:text-faint md:text-[14.5px]" />
            </div>
            <button type="submit" disabled={busy || !text.trim()} aria-label="Send"
              className="grid size-12 shrink-0 place-items-center rounded-full bg-olive text-hero transition hover:bg-olive-deep disabled:opacity-40">
              <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 19V5M5 12l7-7 7 7" /></svg>
            </button>
          </form>
        </div>
      </section>

      <aside className="hidden min-h-0 flex-col gap-4 overflow-y-auto lg:flex">
        <div className="rounded-[24px] border border-line bg-surface p-5">
          <h2 className="text-[17px] font-medium tracking-[-0.01em]">Take it to your phone</h2>
          <p className="mt-1.5 text-[13.5px] leading-relaxed text-muted">The same bot answers on WhatsApp or SMS. Each channel stays off until its secret is set, and it only answers your own number.</p>
          <div className="mt-4 space-y-2.5">
            <Channel name="Your number" on={!!channels?.allowed_senders_set} />
            <Channel name="Twilio (SMS, WhatsApp sandbox)" on={!!channels?.twilio} />
            <Channel name="WhatsApp Cloud API" on={!!channels?.whatsapp_cloud} />
          </div>
          <details className="group mt-4 text-[13px] text-muted">
            <summary className="flex cursor-pointer list-none items-center gap-2 hover:text-ink [&::-webkit-details-marker]:hidden">
              <span aria-hidden className="grid size-5 place-items-center rounded-full border border-line text-[12px] transition group-open:rotate-45">+</span>How to connect
            </summary>
            <ol className="mt-3 list-decimal space-y-1.5 pl-4 leading-relaxed">
              <li>Put your number in <code>CHAT_ALLOWED_SENDERS</code>.</li>
              <li>Expose the app over https and set <code>PUBLIC_BASE_URL</code>.</li>
              <li>Twilio: point "message comes in" at <code>{(channels?.public_base_url || 'https://…')}/webhooks/twilio</code> and set <code>TWILIO_AUTH_TOKEN</code>.</li>
              <li>Or Meta: register <code>/webhooks/whatsapp</code> and set the <code>WHATSAPP_*</code> values.</li>
            </ol>
          </details>
        </div>
        <div className="rounded-[24px] bg-lime-soft p-5 text-olive-deep">
          <h2 className="text-[17px] font-medium tracking-[-0.01em]">Ground rules</h2>
          <ul className="mt-3 space-y-2 text-[13.5px] leading-snug">
            <li className="flex gap-2"><span aria-hidden>✓</span><span>Reads your CV and asks you to confirm it</span></li>
            <li className="flex gap-2"><span aria-hidden>✓</span><span>Ranks founders and shows why, with sources</span></li>
            <li className="flex gap-2"><span aria-hidden>✓</span><span>Drafts and checks emails, same rules as the web app</span></li>
            <li className="flex gap-2"><span aria-hidden>✕</span><span>Never emails a founder. You send it, then reply <em>sent</em></span></li>
            <li className="flex gap-2"><span aria-hidden>✕</span><span>Ignores every number that isn't yours</span></li>
          </ul>
        </div>
      </aside>
    </div>
  )
}

function Channel({ name, on }: { name: string; on: boolean }) {
  return (
    <div className="flex items-center justify-between gap-2 text-[13.5px]">
      <span>{name}</span>
      <span className={cx('inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[12px]', on ? 'bg-good-soft text-good' : 'bg-sunken text-muted')}>
        <span aria-hidden className={cx('size-1.5 rounded-full', on ? 'bg-good' : 'bg-faint')} />{on ? 'on' : 'off'}
      </span>
    </div>
  )
}
