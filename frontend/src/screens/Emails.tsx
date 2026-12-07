import { useEffect, useMemo, useRef, useState } from 'react'
import { api, STATUS_LABEL, type Claim, type Report } from '../api'
import { PageHeader } from '../App'
import { Initials } from '../avatar'
import { Badge, Button, Card, cx, Empty, ExtLink, Spinner, useAsync } from '../ui'

export default function Emails({ go, draftId, health }: { go: (r: string) => void; draftId?: number; health: any }) {
  const list = useAsync(() => api('/drafts'), [draftId])
  const drafts = list.data?.drafts ?? []
  useEffect(() => {
    if (!draftId && drafts.length) go(`emails/${drafts[0].id}`)
  }, [draftId, drafts.length])

  return (
    <div className="max-w-[1400px]">
      <PageHeader title="Review and test" sub="Every sentence about them must trace to a sourced fact. Edit freely; the same checks run on your edits. Test emails only ever go to you." />
      {!list.loading && !drafts.length ? (
        <Empty title="No drafts yet">Open <a className="text-accent underline" href="#people">People</a> and press “Draft email” on someone.</Empty>
      ) : (
        <div className="grid gap-4 xl:grid-cols-[240px_minmax(0,1fr)_360px] lg:grid-cols-[220px_minmax(0,1fr)]">
          <nav aria-label="drafts" className="space-y-0.5 lg:max-h-[calc(100vh-150px)] lg:overflow-y-auto">
            <div className="mb-1.5 px-2.5 text-[11px] font-semibold uppercase tracking-[0.08em] text-faint">{drafts.length} drafts</div>
            {drafts.map((d: any) => (
              <a key={d.id} href={`#emails/${d.id}`} className={cx('flex items-start gap-2.5 rounded-xl px-2.5 py-2 transition', d.id === draftId ? 'bg-surface shadow-sm ring-1 ring-line' : 'hover:bg-sunken')}>
                <Initials name={d.name} size={30} className="mt-0.5" />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-[13.5px] font-medium">{d.name}</span>
                    <span className={cx('size-2 shrink-0 rounded-full', d.ok ? 'bg-good' : 'bg-bad')} title={d.ok ? 'passes all checks' : `${d.errors} errors`} />
                  </div>
                  <div className="truncate text-[12px] text-muted">{d.company}</div>
                  <div className="mt-0.5 truncate text-[11px] text-faint">{STATUS_LABEL[d.status] ?? d.status} · {d.origin.replace('_', ' ')}</div>
                </div>
              </a>
            ))}
          </nav>
          {draftId && <Editor key={draftId} id={draftId} health={health} onChange={list.reload} go={go} />}
        </div>
      )}
    </div>
  )
}

function Editor({ id, health, onChange, go }: { id: number; health: any; onChange: () => void; go: (r: string) => void }) {
  const [d, setD] = useState<any>(null)
  const [subject, setSubject] = useState('')
  const [body, setBody] = useState('')
  const [report, setReport] = useState<Report | null>(null)
  const [busy, setBusy] = useState('')
  const [msg, setMsg] = useState<{ tone: 'good' | 'bad' | 'neutral'; text: React.ReactNode } | null>(null)
  const [suggestions, setSuggestions] = useState<any[]>([])
  const timer = useRef<number | undefined>(undefined)

  const loadDraft = (x: any) => { setD(x); setSubject(x.current.subject); setBody(x.current.body); setReport(x.current.report) }
  useEffect(() => { api(`/drafts/${id}`).then(loadDraft); loadSuggestions() }, [id])
  const loadSuggestions = () => api('/voice').then((v) => setSuggestions(v.suggestions.filter((s: any) => s.status === 'pending')))

  const dirty = d && (subject !== d.current.subject || body !== d.current.body)
  useEffect(() => {        // live validation while typing, debounced
    if (!d || !dirty) return
    clearTimeout(timer.current)
    timer.current = window.setTimeout(() => api<Report>(`/drafts/${id}/validate`, { method: 'POST', json: { subject, body } }).then(setReport), 350)
    return () => clearTimeout(timer.current)
  }, [subject, body])

  async function run(label: string, fn: () => Promise<void>) {
    setBusy(label); setMsg(null)
    try { await fn() } catch (e: any) { setMsg({ tone: 'bad', text: e.data?.message ?? e.message }); if (e.data?.report) setReport(e.data.report) } finally { setBusy('') }
  }
  const save = () => run('save', async () => {
    const r = await api(`/drafts/${id}`, { method: 'PUT', json: { subject, body } })
    loadDraft(r); onChange()
    if (r.saved) setMsg({ tone: 'good', text: <>Saved as revision {r.current.rev}. {r.isolation.checked} other drafts hash-checked: {r.isolation.unchanged ? 'unchanged' : 'CHANGED'}.</> })
    if (r.new_suggestions?.length) loadSuggestions()
  })
  const regenerate = () => run('regen', async () => { const r = await api('/drafts', { method: 'POST', json: { person_id: d.person.id } }); loadDraft(r); onChange(); setMsg({ tone: 'neutral', text: `New revision written by the ${r.current.origin}. ${r.plan?.why ?? ''}` }) })
  const send = () => run('send', async () => {
    if (dirty) await api(`/drafts/${id}`, { method: 'PUT', json: { subject, body } })
    const r = await api(`/drafts/${id}/send`, { method: 'POST' })
    loadDraft(r.draft); onChange()
    const name = r.eml_path.split(/[\\/]/).pop()
    setMsg({ tone: 'good', text: <>{r.detail}. <a className="underline" href={`/api/outbox/${name}`}>Download .eml</a></> })
  })
  const markSent = () => run('mark', async () => {
    const r = await api(`/drafts/${id}/mark-sent`, { method: 'POST', json: { kind: 'marked_sent', detail: 'sent by me from my own mail client' } })
    loadDraft(r); onChange(); setMsg({ tone: 'good', text: <>Logged as sent by you. Follow-up due in 5 days. <a className="underline" href="#tracker">Tracker</a></> })
  })
  const copy = () => { navigator.clipboard?.writeText(`${subject}\n\n${body}`); setMsg({ tone: 'neutral', text: 'Copied subject and body.' }) }
  const decide = (sid: number, decision: string) => api(`/voice/suggestions/${sid}`, { method: 'POST', json: { decision } }).then(loadSuggestions)

  const claims: Claim[] = d?.current.claims ?? []
  const unsupported = useMemo(() => new Set((report?.sentences ?? []).filter((s) => !s.supported).map((s) => s.text)), [report])
  if (!d) return <div className="p-6"><Spinner /></div>
  const p = d.person
  const sentTo = health?.send_mode === 'test' ? 'Send test to me' : 'Create test email (.eml)'

  return (
    <>
      <div className="min-w-0 space-y-3">
        {suggestions.map((s) => (
          <div key={s.id} className="flex flex-wrap items-center gap-3 rounded-lg border border-accent/40 bg-accent-soft px-4 py-2.5 text-[13px]">
            <span>You removed <strong>“{s.value}”</strong> in {new Set(JSON.parse(s.evidence_json).map((e: any) => e.draft_id)).size} drafts. Add it to your banned phrases?</span>
            <span className="ml-auto flex gap-2"><Button variant="primary" onClick={() => decide(s.id, 'keep')}>Keep rule</Button><Button onClick={() => decide(s.id, 'decline')}>No thanks</Button></span>
          </div>
        ))}
        <Card>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div className="flex min-w-0 items-center gap-3">
              <Initials name={p.name} size={40} />
              <div className="min-w-0">
                <div className="truncate text-[15px] font-semibold">{p.name} <span className="font-normal text-muted">· {p.role}, {p.company}</span></div>
                <div className="text-[12px] text-faint">Revision {d.current.rev} · written by {d.current.origin.replace('_', ' ')} · profile v{d.current.profile_version_id}</div>
              </div>
            </div>
            <div className="flex gap-1.5">
              <Button variant="ghost" onClick={() => go(`people/${p.id}`)}>Profile</Button>
              <Button variant="ghost" onClick={() => go(`inspector/draft/${id}`)}>Trace</Button>
            </div>
          </div>
          <label className="mb-1 block text-[12px] font-medium text-muted" htmlFor="subj">Subject</label>
          <input id="subj" className="mb-3 w-full rounded-lg border border-line bg-surface px-3 py-2 font-serif text-[19px] outline-none transition focus:border-ink/30 focus:ring-4 focus:ring-[var(--accent-soft)]" value={subject} onChange={(e) => setSubject(e.target.value)} />
          <label className="mb-1 block text-[12px] font-medium text-muted" htmlFor="body">Body</label>
          <textarea id="body" className="min-h-[300px] w-full rounded-lg border border-line bg-surface px-3.5 py-3 text-[14.5px] leading-[1.7] outline-none transition focus:border-ink/30 focus:ring-4 focus:ring-[var(--accent-soft)]" value={body} onChange={(e) => setBody(e.target.value)} />
          <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[11.5px] font-medium">
            <span className={cx('rounded-full px-2.5 py-0.5', report && report.words > 90 ? 'bg-bad-soft text-bad' : 'bg-sunken text-muted')}>{report?.words ?? 0} / 90 words</span>
            <span className={cx('rounded-full px-2.5 py-0.5', report?.ok ? 'bg-good-soft text-good' : 'bg-bad-soft text-bad')}>{report?.ok ? '✓ passes all checks' : `${report?.errors.length ?? 0} to fix`}</span>
            {dirty && <span className="rounded-full bg-warn-soft px-2.5 py-0.5 text-warn">unsaved</span>}
          </div>
          {report && (report.errors.length > 0 || report.warnings.length > 0) && (
            <ul className="mt-3 space-y-1 text-[12.5px]">
              {report.errors.map((e, i) => <li key={i} className="text-bad">✕ {e.message}</li>)}
              {report.warnings.map((w, i) => <li key={i} className="text-warn">! {w.message}</li>)}
            </ul>
          )}
          <div className="mt-4 flex flex-wrap gap-2 border-t border-line pt-3">
            <Button variant="primary" onClick={send} disabled={!!busy || (report ? !report.ok : false)} title={report && !report.ok ? 'fix the errors first' : undefined}>{busy === 'send' ? <Spinner /> : null}{sentTo}</Button>
            <Button onClick={save} disabled={!dirty || !!busy}>{busy === 'save' && <Spinner />}Save</Button>
            <Button onClick={regenerate} disabled={!!busy}>{busy === 'regen' && <Spinner />}Regenerate</Button>
            <Button onClick={copy}>Copy</Button>
            <Button variant="ghost" onClick={markSent} disabled={!!busy} title="Log that you sent it yourself from your own mail client">Mark as sent by me</Button>
          </div>
          {msg && <p className={cx('mt-3 rounded-md px-3 py-2 text-[13px]', msg.tone === 'good' ? 'bg-good-soft text-good' : msg.tone === 'bad' ? 'bg-bad-soft text-bad' : 'bg-sunken text-muted')}>{msg.text}</p>}
        </Card>
        <Card title="How it reads" action={<span className="text-[11.5px] text-faint">red = no fact supports this sentence</span>}>
          <div className="whitespace-pre-wrap text-[13.5px] leading-relaxed">
            {(report?.sentences ?? []).map((s, i) => (
              <span key={i} className={cx(unsupported.has(s.text) && 'rounded bg-bad-soft text-bad underline decoration-bad/50 decoration-wavy')} title={s.claim_id ? `supported by ${s.claim_id}` : undefined}>{s.text}{' '}</span>
            ))}
          </div>
        </Card>
      </div>

      <div className="space-y-3 lg:col-span-2 xl:col-span-1">
        <Card title="Evidence used">
          <ul className="space-y-3">
            {claims.map((c) => (
              <li key={c.id} className={cx('border-l-2 pl-3 text-[12.5px]', c.side === 'me' ? 'border-plum/50' : 'border-them/50')}>
                <div className="mb-0.5 flex items-center gap-1.5">
                  <span className={cx('rounded px-1.5 py-px text-[10.5px] font-semibold uppercase tracking-wide', c.side === 'me' ? 'bg-plum-soft text-plum' : 'bg-them-soft text-them')}>{c.side === 'me' ? 'you' : 'them'}</span>
                  <span className="text-faint">{c.kind.replace('_', ' ')}</span>
                </div>
                <div className="font-medium">{c.phrasing}</div>
                <div className="line-clamp-3 text-muted" title={c.text}>{c.text}</div>
                {c.excerpt && <blockquote className="mt-1 border-l-2 border-line pl-2 text-faint">“{c.excerpt.slice(0, 200)}{c.excerpt.length > 200 && '…'}”</blockquote>}
                <div className="mt-0.5 text-faint">{c.url ? <ExtLink href={c.url}>source</ExtLink> : c.source}{c.note && ` · ${c.note}`}</div>
              </li>
            ))}
          </ul>
        </Card>
        <Card title="Activity">
          {d.events.length ? (
            <ul className="space-y-1.5 text-[12.5px]">
              {d.events.map((e: any) => <li key={e.id}><Badge>{STATUS_LABEL[e.kind] ?? e.kind}</Badge> <span className="text-faint">{e.at.replace('T', ' ')}</span><div className="text-muted">{e.detail}</div></li>)}
            </ul>
          ) : <p className="text-[12.5px] text-muted">Nothing yet. A test email goes to you only; “mark as sent” records that you sent it yourself.</p>}
        </Card>
        <Card title={`Revisions (${d.revisions.length})`}>
          <ol className="space-y-1 text-[12.5px]">
            {d.revisions.slice().reverse().map((r: any) => (
              <li key={r.id} className="flex justify-between gap-2"><span>rev {r.rev} · {r.origin.replace('_', ' ')}</span><span className="font-mono text-[11px] text-faint">{r.body_hash.slice(0, 8)}</span></li>
            ))}
          </ol>
        </Card>
      </div>
    </>
  )
}
