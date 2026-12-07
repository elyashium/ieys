import { useEffect, useState, type ReactNode } from 'react'
import { api } from '../api'
import { cx } from '../ui'

type S = { founder_sending: boolean; daily_limit: number; send_mode: string; smtp_host: string; smtp_port: number; smtp_user: string; password_set: boolean; from_name: string; my_addresses: string[]; llm: boolean; model: string; provider?: string; public?: boolean }

const PRESETS = [
  { id: 'gmail', label: 'Gmail', host: 'smtp.gmail.com', port: 587, hint: 'Gmail needs an app password: Google Account, Security, App passwords.' },
  { id: 'outlook', label: 'Outlook', host: 'smtp.office365.com', port: 587, hint: 'Outlook and Microsoft 365 use port 587 with STARTTLS.' },
  { id: 'other', label: 'Other', host: '', port: 587, hint: 'Any server with STARTTLS on 587, or SSL on 465.' },
]
const input = 'w-full rounded-lg border border-line bg-surface px-3 py-2 text-[13.5px] outline-none transition placeholder:text-faint focus:border-ink/30 focus:ring-4 focus:ring-[var(--accent-soft)]'

/** Custom sending: your mail server and your own addresses. Saved to .data/ on this machine, never to git. */
export default function Settings({ onClose }: { onClose: () => void }) {
  const [s, setS] = useState<S | null>(null)
  const [pass, setPass] = useState('')
  const [addrs, setAddrs] = useState<string[]>([])
  const [typing, setTyping] = useState('')
  const [busy, setBusy] = useState<'' | 'save' | 'test'>('')
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null)
  const [other, setOther] = useState(false)

  useEffect(() => { api<S>('/settings').then((x) => { setS(x); setAddrs(x.my_addresses) }) }, [])
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [])
  if (!s) return null
  const set = (k: keyof S, v: any) => setS({ ...s, [k]: v })
  const preset = other ? 'other' : PRESETS.find((p) => p.host && p.host === s.smtp_host)?.id ?? (s.smtp_host ? 'other' : 'gmail')
  const hint = PRESETS.find((p) => p.id === preset)!.hint

  function add(v: string) {
    const a = v.trim().replace(/,$/, '')
    if (a && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(a) && !addrs.includes(a)) setAddrs([...addrs, a])
    setTyping('')
  }
  function pick(id: string) {
    const p = PRESETS.find((x) => x.id === id)!
    setOther(id === 'other')
    if (id !== 'other') setS({ ...s!, smtp_host: p.host, smtp_port: p.port })
  }
  async function save(test = false) {
    setBusy(test ? 'test' : 'save'); setNote(null)
    try {
      const list = typing.trim() ? [...addrs, typing.trim()] : addrs
      const r = await api<S>('/settings', { method: 'PUT', json: { send_mode: s!.send_mode, smtp_host: s!.smtp_host, smtp_port: s!.smtp_port,
        smtp_user: s!.smtp_user, smtp_pass: pass, from_name: s!.from_name, my_addresses: list.join(', '),
        ...(s!.public ? {} : { founder_sending: s!.founder_sending ? 'on' : 'off', daily_limit: String(s!.daily_limit) }) } })
      setS({ ...s!, ...r }); setAddrs(r.my_addresses); setPass(''); setTyping('')
      if (test) {
        const c = await api<{ ok: boolean; message: string }>('/settings/check-smtp', { method: 'POST' })
        setNote({ ok: c.ok, text: c.message })
      } else setNote({ ok: true, text: 'Saved' })
    } catch (e: any) { setNote({ ok: false, text: e.message }) } finally { setBusy('') }
  }

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-[rgb(29_27_24/0.18)] backdrop-blur-[2px]" onClick={onClose}>
      <aside role="dialog" aria-label="Settings" onClick={(e) => e.stopPropagation()}
        className="flex h-full w-full max-w-[440px] flex-col border-l border-line bg-bg shadow-[-24px_0_60px_-30px_rgb(0_0_0/0.35)]">
        <header className="flex items-start justify-between px-6 pb-4 pt-5">
          <div>
            <h2 className="font-serif text-[28px] leading-none">Settings</h2>
            <p className="mt-1.5 text-[12px] text-faint">{s.public ? 'Kept in your private workspace for this browser.' : 'Kept on this machine in .data/. Never in git.'}</p>
          </div>
          <button aria-label="Close" onClick={onClose} className="-mr-2 grid size-8 place-items-center rounded-full text-[15px] text-muted hover:bg-sunken hover:text-ink">✕</button>
        </header>

        <div className="flex-1 space-y-7 overflow-y-auto px-6 pb-6">
          <Section title="Writer">
            <div className="flex items-center gap-3 rounded-xl bg-sunken px-3.5 py-3">
              <span className={cx('size-2 shrink-0 rounded-full', s.llm ? 'bg-good shadow-[0_0_0_4px_var(--good-soft)]' : 'bg-faint')} />
              <div className="min-w-0">
                <div className="text-[13.5px] font-medium">{s.llm ? s.model : 'Template only'}</div>
                <div className="text-[12px] text-muted">{!s.llm ? 'No model running: a template writes the drafts.'
                  : s.provider === 'groq' ? 'Through Groq. Your confirmed facts and the startup pages are sent to Groq to write.'
                  : 'Local model through Ollama. Nothing leaves this laptop.'}</div>
              </div>
            </div>
          </Section>

          {s.public && (
            <Section title="Sending">
              <p className="rounded-xl bg-sunken px-3.5 py-3 text-[12.5px] leading-relaxed text-muted">
                The online version never sends email. “Save as .eml” downloads the draft addressed to you, or copy it, then send it from your own inbox.
                Run ieys on your own machine to send through your own SMTP.
              </p>
            </Section>
          )}
          {!s.public && <Section title="When you press send">
            <div className="grid grid-cols-2 gap-1 rounded-xl bg-sunken p-1">
              {[['dry', 'Save a .eml file', 'nothing leaves'], ['send', 'Send by SMTP', 'to your addresses']].map(([v, l, sub]) => (
                <button key={v} onClick={() => set('send_mode', v)} aria-pressed={s.send_mode === v}
                  className={cx('rounded-lg px-3 py-2 text-left transition', s.send_mode === v ? 'bg-surface shadow-sm ring-1 ring-line' : 'text-muted hover:text-ink')}>
                  <span className="block text-[13px] font-medium">{l}</span>
                  <span className="block text-[11.5px] text-faint">{sub}</span>
                </button>
              ))}
            </div>
          </Section>}

          <Section title="Your addresses" hint={s.public ? 'Used as the To of your .eml drafts.' : 'Test copies go here. Press Enter after each one.'}>
            <div className="flex flex-wrap items-center gap-1.5 rounded-lg border border-line bg-surface p-1.5 transition focus-within:border-ink/30 focus-within:ring-4 focus-within:ring-[var(--accent-soft)]">
              {addrs.map((a) => (
                <span key={a} className="inline-flex items-center gap-1 rounded-md bg-them-soft py-0.5 pl-2 pr-0.5 text-[12.5px] text-them">
                  {a}
                  <button aria-label={`remove ${a}`} onClick={() => setAddrs(addrs.filter((x) => x !== a))} className="grid size-5 place-items-center rounded text-[13px] opacity-60 hover:opacity-100">×</button>
                </span>
              ))}
              <input value={typing} onChange={(e) => setTyping(e.target.value)} onBlur={() => typing && add(typing)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); add(typing) }
                  else if (e.key === 'Backspace' && !typing && addrs.length) setAddrs(addrs.slice(0, -1))
                }}
                placeholder={addrs.length ? 'add another' : 'you@gmail.com'} className="min-w-[150px] flex-1 bg-transparent px-1.5 py-1 text-[13px] outline-none placeholder:text-faint" />
            </div>
          </Section>

          {!s.public && <Section title="Send to founders" hint="Campaigns only. Off by default.">
            <label className="flex cursor-pointer items-start gap-3 rounded-xl bg-sunken px-3.5 py-3">
              <input type="checkbox" className="mt-1" checked={s.founder_sending} onChange={(e) => set('founder_sending', e.target.checked)} />
              <span className="text-[12.5px] leading-relaxed text-muted">
                <span className="block text-[13.5px] font-medium text-ink">Let campaigns email founders by SMTP</span>
                Only approved emails, only to addresses that were verified or published by the company, each with a line
                saying you will not write again if they reply no. Needs “Send by SMTP” and a mail server below.
              </span>
            </label>
            {s.founder_sending && (
              <label className="mt-3 flex items-center justify-between gap-3 text-[13px]">
                <span className="text-muted">At most this many founder emails a day</span>
                <input type="number" min={1} max={50} value={s.daily_limit} onChange={(e) => set('daily_limit', Math.max(1, Math.min(50, Number(e.target.value) || 1)))}
                  className="w-20 rounded-lg border border-line bg-surface px-2 py-1.5 text-right" />
              </label>
            )}
          </Section>}

          {!s.public && <Section title="Mail server" hint={s.send_mode === 'dry' ? 'Only used when sending by SMTP.' : undefined}>
            <div className="mb-3 flex gap-1.5">
              {PRESETS.map((p) => (
                <button key={p.id} onClick={() => pick(p.id)} aria-pressed={preset === p.id}
                  className={cx('rounded-full border px-3 py-1 text-[12.5px] transition', preset === p.id ? 'border-ink bg-ink text-bg' : 'border-line text-muted hover:border-faint hover:text-ink')}>{p.label}</button>
              ))}
            </div>
            <div className="space-y-3">
              {preset === 'other' && (
                <div className="grid grid-cols-[1fr_84px] gap-2">
                  <Field label="Host"><input className={input} value={s.smtp_host} onChange={(e) => set('smtp_host', e.target.value)} placeholder="smtp.example.com" /></Field>
                  <Field label="Port"><input className={input} inputMode="numeric" value={s.smtp_port} onChange={(e) => set('smtp_port', e.target.value)} /></Field>
                </div>
              )}
              <Field label="Your name, as recipients see it"><input className={input} value={s.from_name} onChange={(e) => set('from_name', e.target.value)} placeholder="First Last" /></Field>
              <Field label="Login"><input className={input} value={s.smtp_user} onChange={(e) => set('smtp_user', e.target.value)} placeholder="you@gmail.com" autoComplete="username" /></Field>
              <Field label="App password" aside={s.password_set ? <span className="inline-flex items-center gap-1 text-good"><span className="size-1.5 rounded-full bg-good" />saved</span> : undefined}>
                <input type="password" autoComplete="new-password" className={input} value={pass} onChange={(e) => setPass(e.target.value)} placeholder={s.password_set ? 'leave blank to keep it' : '16 characters, no spaces'} />
              </Field>
              <p className="text-[12px] text-faint">{hint} The password is never shown again.</p>
            </div>
          </Section>}
        </div>

        <footer className="border-t border-line px-6 py-3.5">
          {note && <p className={cx('mb-2.5 flex items-start gap-1.5 text-[12.5px]', note.ok ? 'text-good' : 'text-bad')}><span>{note.ok ? '✓' : '✕'}</span><span>{note.text}</span></p>}
          <div className="flex items-center justify-end gap-2">
            {!s.public && <button onClick={() => save(true)} disabled={!!busy} className="rounded-lg px-3.5 py-2 text-[13px] text-muted hover:bg-sunken hover:text-ink disabled:opacity-50">{busy === 'test' ? 'Testing…' : 'Test login'}</button>}
            <button onClick={() => save(false)} disabled={!!busy} className="rounded-lg bg-ink px-5 py-2 text-[13px] font-medium text-bg hover:opacity-90 disabled:opacity-50">{busy === 'save' ? 'Saving…' : 'Save'}</button>
          </div>
        </footer>
      </aside>
    </div>
  )
}

function Section({ title, hint, children }: { title: string; hint?: string; children: ReactNode }) {
  return (
    <section>
      <div className="mb-2 flex items-baseline justify-between gap-3">
        <h3 className="text-[13px] font-semibold">{title}</h3>
        {hint && <span className="text-right text-[11.5px] text-faint">{hint}</span>}
      </div>
      {children}
    </section>
  )
}

function Field({ label, aside, children }: { label: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 flex items-center justify-between text-[12px] text-muted">{label}{aside && <span className="text-[11.5px]">{aside}</span>}</span>
      {children}
    </label>
  )
}
