import { useEffect, useState } from 'react'
import { api } from '../api'
import { cx } from '../ui'
import { field } from './Home'

type S = { send_mode: string; smtp_host: string; smtp_port: number; smtp_user: string; password_set: boolean; from_name: string; my_addresses: string[]; llm: boolean; model: string }

/** Custom sending: your SMTP and your own addresses. Saved to .data/ on this machine, never to git. */
export default function Settings({ onClose }: { onClose: () => void }) {
  const [s, setS] = useState<S | null>(null)
  const [pass, setPass] = useState('')
  const [mine, setMine] = useState('')
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null)
  useEffect(() => { api<S>('/settings').then((x) => { setS(x); setMine(x.my_addresses.join(', ')) }) }, [])
  if (!s) return null
  const set = (k: keyof S, v: any) => setS({ ...s, [k]: v })

  async function save(check = false) {
    setNote(null)
    const r = await api<S>('/settings', { method: 'PUT', json: { send_mode: s!.send_mode, smtp_host: s!.smtp_host, smtp_port: s!.smtp_port,
      smtp_user: s!.smtp_user, smtp_pass: pass, from_name: s!.from_name, my_addresses: mine } })
    setS({ ...s!, ...r }); setPass('')
    if (check) {
      const c = await api<{ ok: boolean; message: string }>('/settings/check-smtp', { method: 'POST' })
      setNote({ ok: c.ok, text: c.message })
    } else setNote({ ok: true, text: 'Saved.' })
  }

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/30 p-0 md:items-center md:p-6" onClick={onClose}>
      <div className="max-h-[92vh] w-full max-w-[520px] overflow-y-auto rounded-t-3xl bg-bg p-6 md:rounded-3xl" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Settings">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="font-serif text-[30px]">Settings</h2>
          <button onClick={onClose} className="text-[14px] text-muted hover:text-ink">Close</button>
        </div>
        <p className="mb-4 text-[13px] text-muted">Writer: {s.llm ? `${s.model} (local)` : 'template (no model running)'}</p>

        <h3 className="mb-2 text-[12px] font-semibold uppercase tracking-wide text-faint">Sending</h3>
        <div className="mb-3 grid grid-cols-2 gap-2">
          {[['dry', 'Save .eml only'], ['send', 'Send by SMTP']].map(([v, l]) => (
            <button key={v} onClick={() => set('send_mode', v)} className={cx('rounded-xl border px-3 py-2.5 text-[14px]', s.send_mode === v ? 'border-ink bg-accent text-accent-ink' : 'border-line bg-surface')}>{l}</button>
          ))}
        </div>
        <label className="mb-2.5 block"><span className="text-[13px] text-muted">My addresses (the only ones ieys will send to)</span>
          <input className={cx(field, 'mt-1')} value={mine} onChange={(e) => setMine(e.target.value)} placeholder="me@gmail.com, me@college.edu" /></label>
        <label className="mb-2.5 block"><span className="text-[13px] text-muted">From name</span>
          <input className={cx(field, 'mt-1')} value={s.from_name} onChange={(e) => set('from_name', e.target.value)} placeholder="Your name" /></label>
        <div className="mb-2.5 grid grid-cols-[1fr_90px] gap-2">
          <label><span className="text-[13px] text-muted">SMTP host</span><input className={cx(field, 'mt-1')} value={s.smtp_host} onChange={(e) => set('smtp_host', e.target.value)} placeholder="smtp.gmail.com" /></label>
          <label><span className="text-[13px] text-muted">Port</span><input className={cx(field, 'mt-1')} value={s.smtp_port} onChange={(e) => set('smtp_port', e.target.value)} /></label>
        </div>
        <label className="mb-2.5 block"><span className="text-[13px] text-muted">SMTP user</span>
          <input className={cx(field, 'mt-1')} value={s.smtp_user} onChange={(e) => set('smtp_user', e.target.value)} placeholder="you@gmail.com" /></label>
        <label className="mb-4 block"><span className="text-[13px] text-muted">App password {s.password_set && <span className="text-good">· saved</span>}</span>
          <input type="password" autoComplete="new-password" className={cx(field, 'mt-1')} value={pass} onChange={(e) => setPass(e.target.value)} placeholder={s.password_set ? 'leave blank to keep' : 'a Gmail app password works'} /></label>
        {note && <p className={cx('mb-3 rounded-xl px-3 py-2 text-[13px]', note.ok ? 'bg-good-soft text-good' : 'bg-bad-soft text-bad')}>{note.text}</p>}
        <div className="flex gap-2">
          <button onClick={() => save(false)} className="flex-1 rounded-xl bg-accent py-2.5 text-[14px] font-semibold text-accent-ink hover:opacity-90">Save</button>
          <button onClick={() => save(true)} className="rounded-xl border border-line px-4 py-2.5 text-[14px] hover:bg-sunken">Save and test login</button>
        </div>
        <p className="mt-4 text-[12px] leading-relaxed text-faint">Stored in .data/ on this machine, never in git; the password is never shown again. During the Proofr assignment ieys only sends to your own addresses. Founders get your email from your own inbox, when you choose.</p>
      </div>
    </div>
  )
}
