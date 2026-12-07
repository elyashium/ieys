import { Fragment, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { PageHeader } from '../App'
import { Eyes } from '../brand'
import { Badge, Button, Card, cx } from '../ui'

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
    <div className="max-w-6xl">
      <div className="hidden md:block">
        <PageHeader title="Chat with ieys" sub="The whole flow as a conversation: paste your CV, ask for matches, read why, get a draft, reply send. The same bot connects to WhatsApp or SMS, and it never emails a founder."
          action={<Button variant="ghost" onClick={reset}>Start over</Button>} />
      </div>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        {/* phones: a full-screen messenger; from md up: a panel beside the setup notes */}
        <section className="fixed inset-0 z-40 flex h-[100dvh] flex-col overflow-hidden bg-surface md:static md:z-auto md:h-[calc(100vh-190px)] md:min-h-[480px] md:rounded-2xl md:border md:border-line">
          <header className="flex items-center gap-3 border-b border-line px-3 py-2 pt-[max(0.5rem,env(safe-area-inset-top))] md:px-4 md:py-2.5">
            <a href="#home" aria-label="Back to ieys" className="-ml-1 grid size-10 place-items-center rounded-full text-[20px] text-muted hover:bg-sunken hover:text-ink focus-visible:outline-2 md:hidden">‹</a>
            <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-marker text-[#1d1b18]"><Eyes size={30} /></span>
            <div className="min-w-0 flex-1">
              <div className="font-hand text-[24px] font-bold leading-none">ieys</div>
              <div className="truncate text-[12.5px] text-faint" aria-live="polite">{busy ? 'typing…' : 'your founder-finding friend'}</div>
            </div>
            <button onClick={reset} className="rounded-full px-3 py-2 text-[13px] text-muted hover:bg-sunken hover:text-ink md:hidden">Start over</button>
          </header>
          <div className="flex-1 space-y-2.5 overflow-y-auto overscroll-contain bg-sunken px-3 py-4 md:px-5" aria-live="polite">
            {msgs.map((m, i) => (
              <div key={i} className={cx('flex', m.direction === 'in' ? 'justify-end' : 'justify-start')}>
                <div className={cx('max-w-[88%] whitespace-pre-wrap break-words rounded-2xl px-3.5 py-2.5 text-[15px] leading-relaxed shadow-[0_1px_0_var(--line)] md:max-w-[80%] md:text-[13.5px] md:py-2',
                  m.direction === 'in' ? 'rounded-br-md bg-accent text-accent-ink' : 'rounded-bl-md border border-line bg-surface text-ink')}>
                  <Rich text={m.text} />
                </div>
              </div>
            ))}
            {busy && (
              <div className="flex" aria-label="ieys is typing">
                <div className="flex gap-1 rounded-2xl rounded-bl-md border border-line bg-surface px-3.5 py-3">
                  {[0, 1, 2].map((d) => <span key={d} className="size-1.5 rounded-full bg-faint motion-safe:animate-pulse" style={{ animationDelay: `${d * 160}ms` }} />)}
                </div>
              </div>
            )}
            <div ref={end} />
          </div>
          <div className="border-t border-line bg-surface pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-2">
            <div className="mb-2 flex gap-1.5 overflow-x-auto px-3 [mask-image:linear-gradient(to_right,black_85%,transparent)] [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
              {QUICK.map((q) => (
                <button key={q} onClick={() => send(q)} disabled={busy} className="shrink-0 rounded-full border border-line bg-bg px-3 py-1.5 text-[13px] text-muted hover:border-faint hover:text-ink focus-visible:outline-2 disabled:opacity-50 md:py-1 md:text-[12px]">{q}</button>
              ))}
              <span className="w-6 shrink-0" aria-hidden />
            </div>
            <form className="flex items-end gap-2 px-3" onSubmit={(e) => { e.preventDefault(); send(text) }}>
              <input ref={file} type="file" accept="application/pdf" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) sendPdf(f); e.target.value = '' }} />
              <button type="button" aria-label="Attach your CV (PDF)" title="Attach your CV (PDF)" onClick={() => file.current?.click()}
                className="grid size-11 shrink-0 place-items-center rounded-full text-muted hover:bg-sunken hover:text-ink focus-visible:outline-2 md:size-10">
                <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M21 11.5l-8.6 8.6a5.5 5.5 0 01-7.8-7.8l9.2-9.2a3.7 3.7 0 015.2 5.2l-9.2 9.2a1.8 1.8 0 01-2.6-2.6l8.5-8.5" /></svg>
              </button>
              <textarea value={text} onChange={(e) => setText(e.target.value)} rows={1} placeholder="message ieys, or paste your CV" aria-label="Message"
                onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && window.matchMedia('(min-width: 768px)').matches) { e.preventDefault(); send(text) } }}
                className="max-h-36 min-h-11 flex-1 resize-none rounded-3xl border border-line bg-bg px-4 py-2.5 text-[16px] leading-snug outline-none focus:border-ink/40 md:min-h-10 md:rounded-xl md:text-[14px]" />
              <button type="submit" disabled={busy || !text.trim()} aria-label="Send"
                className="grid size-11 shrink-0 place-items-center rounded-full bg-accent text-accent-ink hover:opacity-90 focus-visible:outline-2 disabled:opacity-40 md:h-10 md:w-auto md:rounded-xl md:px-4">
                <svg className="md:hidden" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 19V5M5 12l7-7 7 7" /></svg>
                <span className="hidden text-[14px] font-semibold md:inline">Send</span>
              </button>
            </form>
          </div>
        </section>

        <div className="hidden space-y-4 md:block">
          <Card title="Put ieys on your phone">
            <div className="space-y-3 px-4 py-3 text-[13px]">
              <p className="text-muted">The bot above is one engine with three doors. Each remote door stays shut until you set its secret in <code>.env</code>, checks every request's signature, and only answers your own number.</p>
              <Channel name="Allowed numbers" on={!!channels?.allowed_senders_set} hint="CHAT_ALLOWED_SENDERS" />
              <Channel name="SMS or WhatsApp via Twilio" on={!!channels?.twilio} hint="/webhooks/twilio" />
              <Channel name="WhatsApp Cloud API" on={!!channels?.whatsapp_cloud} hint="/webhooks/whatsapp" />
              <ol className="list-decimal space-y-1.5 pl-4 text-muted">
                <li>Put your number in <code>CHAT_ALLOWED_SENDERS</code>.</li>
                <li>Expose the app over https, for example <code>cloudflared tunnel --url localhost:8000</code>, and set <code>PUBLIC_BASE_URL</code>.</li>
                <li>Twilio: paste <code>{(channels?.public_base_url || 'https://…')}/webhooks/twilio</code> as the "message comes in" URL, set <code>TWILIO_AUTH_TOKEN</code>. Works for SMS and the free WhatsApp sandbox.</li>
                <li>Or Meta: register <code>/webhooks/whatsapp</code> with your verify token and set the <code>WHATSAPP_*</code> values.</li>
              </ol>
            </div>
          </Card>
          <Card title="What it will and won't do">
            <ul className="space-y-1.5 px-4 py-3 text-[13px] text-muted">
              <li>✓ reads a pasted or attached CV and asks you to confirm it</li>
              <li>✓ ranks founders and tells you why, with sources</li>
              <li>✓ drafts, edits and checks emails, same rules as the web app</li>
              <li>✓ <em>send</em> makes a test copy to you, nothing more</li>
              <li>✗ never emails a founder; you send it yourself, then reply <em>sent</em></li>
              <li>✗ ignores every number that isn't yours</li>
            </ul>
          </Card>
        </div>
      </div>
    </div>
  )
}

function Channel({ name, on, hint }: { name: string; on: boolean; hint: string }) {
  return (
    <div className="flex items-center justify-between gap-2 border-b border-line pb-2 last:border-0">
      <div><div className="font-medium">{name}</div><div className="font-mono text-[11.5px] text-faint">{hint}</div></div>
      <Badge tone={on ? 'good' : 'neutral'}>{on ? 'on' : 'off'}</Badge>
    </div>
  )
}
