import { useState } from 'react'
import { api, STATUS_LABEL } from '../api'
import { PageHeader } from '../App'
import { Badge, Button, cx, Empty, Stat, useAsync } from '../ui'

const COLUMNS = ['drafted', 'previewed', 'test_sent', 'marked_sent', 'follow_up_due', 'replied', 'bounced', 'closed']
const TONE: Record<string, any> = { follow_up_due: 'warn', replied: 'good', bounced: 'bad', marked_sent: 'accent', test_sent: 'neutral', closed: 'neutral' }

export default function Tracker({ go }: { go: (r: string) => void }) {
  const { data, reload } = useAsync(() => api('/outreach'), [])
  const [view, setView] = useState<'table' | 'board'>(() => { try { return (localStorage.getItem('cg.tracker.view') as any) || 'table' } catch { return 'table' } })
  const [note, setNote] = useState<Record<number, string>>({})
  const setV = (v: 'table' | 'board') => { setView(v); try { localStorage.setItem('cg.tracker.view', v) } catch { /* ignore */ } }
  const log = (pid: number, kind: string, detail = '') => api(`/outreach/${pid}/events`, { method: 'POST', json: { kind, detail } }).then(reload)
  const rows = data?.rows ?? []
  const s = data?.stats

  return (
    <div className="max-w-6xl">
      <PageHeader title="Outreach tracker" sub="Who you contacted and what happened next. A self-test or a preview never counts as contacting a founder; only “sent by me” does, and it starts a 5-day follow-up clock."
        action={<div className="flex gap-2">
          <div className="flex rounded-md border border-line bg-surface p-0.5">
            {(['table', 'board'] as const).map((v) => <button key={v} onClick={() => setV(v)} aria-pressed={view === v} className={cx('rounded px-3 py-1 text-[12.5px] capitalize', view === v ? 'bg-accent text-accent-ink' : 'text-muted')}>{v}</button>)}
          </div>
          <a href="/api/outreach.csv" className="inline-flex items-center rounded-md border border-line bg-surface px-3 py-1.5 text-[13px] font-medium hover:bg-sunken">Export CSV</a>
        </div>} />
      {s && (
        <div className="mb-5 grid grid-cols-2 gap-3 md:grid-cols-5">
          <Stat label="Founders contacted" value={s.founders_contacted} hint="marked as sent by you" />
          <Stat label="Replied" value={s.replied} />
          <Stat label="Bounced" value={s.bounced} />
          <Stat label="Follow-up due" value={s.follow_up_due} />
          <Stat label="Self-tests" value={s.self_tests} hint="copies sent to you" />
        </div>
      )}
      {!rows.length ? <Empty title="Nothing tracked yet">Drafts appear here as soon as you write one.</Empty> : view === 'table' ? (
        <div className="overflow-x-auto rounded-lg border border-line bg-surface">
          <table className="w-full min-w-[760px] text-left text-[13px]">
            <thead className="border-b border-line text-[11.5px] uppercase tracking-wide text-faint">
              <tr><th className="px-4 py-2">Person</th><th className="px-2 py-2">Status</th><th className="px-2 py-2">Last event</th><th className="px-2 py-2">Follow-up</th><th className="px-2 py-2">Notes</th><th className="px-4 py-2 text-right">Log</th></tr>
            </thead>
            <tbody>
              {rows.map((r: any) => (
                <tr key={r.id} className="border-b border-line last:border-0 align-top">
                  <td className="px-4 py-2.5"><button className="text-left font-medium hover:underline" onClick={() => go(`people/${r.id}`)}>{r.name}</button><div className="text-[12px] text-muted">{r.company}</div></td>
                  <td className="px-2 py-2.5"><Badge tone={TONE[r.status]}>{STATUS_LABEL[r.status] ?? r.status}</Badge>{r.test_sends > 0 && <div className="mt-1 text-[11.5px] text-faint">{r.test_sends} self-test{r.test_sends > 1 && 's'}</div>}</td>
                  <td className="px-2 py-2.5 text-muted">{r.last_event_at?.replace('T', ' ').slice(0, 16) ?? '–'}</td>
                  <td className="px-2 py-2.5">{r.follow_up_due ? <span className={r.status === 'follow_up_due' ? 'font-semibold text-warn' : 'text-muted'}>{r.follow_up_due.slice(0, 10)}</span> : <span className="text-faint">–</span>}</td>
                  <td className="px-2 py-2.5">
                    {r.notes.map((n: string, i: number) => <div key={i} className="text-[12px] text-muted">{n}</div>)}
                    <form className="mt-1" onSubmit={(e) => { e.preventDefault(); if (note[r.id]?.trim()) { log(r.id, 'note', note[r.id]); setNote({ ...note, [r.id]: '' }) } }}>
                      <input className="w-40 rounded border border-line bg-surface px-2 py-0.5 text-[12px]" placeholder="add note" value={note[r.id] ?? ''} onChange={(e) => setNote({ ...note, [r.id]: e.target.value })} />
                    </form>
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    <div className="flex flex-wrap justify-end gap-1">
                      {!r.contacted && <Button variant="ghost" onClick={() => log(r.id, 'marked_sent', 'sent by me from my own mail client')}>Sent</Button>}
                      <Button variant="ghost" onClick={() => log(r.id, 'replied')}>Replied</Button>
                      <Button variant="ghost" onClick={() => log(r.id, 'bounced')}>Bounced</Button>
                      <Button variant="ghost" onClick={() => log(r.id, 'closed')}>Close</Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="flex gap-3 overflow-x-auto pb-2">
          {COLUMNS.map((c) => {
            const items = rows.filter((r: any) => r.status === c)
            return (
              <div key={c} className="w-56 shrink-0 rounded-lg border border-line bg-sunken p-2">
                <div className="mb-2 flex items-center justify-between px-1 text-[12px] font-semibold"><span>{STATUS_LABEL[c]}</span><span className="text-faint">{items.length}</span></div>
                <div className="space-y-2">
                  {items.map((r: any) => (
                    <button key={r.id} onClick={() => go(`people/${r.id}`)} className="block w-full rounded-md border border-line bg-surface p-2 text-left hover:border-accent">
                      <div className="font-medium">{r.name}</div><div className="text-[12px] text-muted">{r.company}</div>
                      {r.follow_up_due && <div className="mt-1 text-[11.5px] text-warn">follow up {r.follow_up_due.slice(0, 10)}</div>}
                    </button>
                  ))}
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
