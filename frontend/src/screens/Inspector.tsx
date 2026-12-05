import { useState } from 'react'
import { api } from '../api'
import { PageHeader } from '../App'
import { Badge, Card, cx, Stat, useAsync } from '../ui'

export default function Inspector({ draftId }: { draftId?: number }) {
  const { data } = useAsync(() => api('/runs?limit=200'), [])
  const trace = useAsync(() => (draftId ? api(`/drafts/${draftId}/trace`) : Promise.resolve(null)), [draftId])
  const [open, setOpen] = useState<number | null>(null)
  const detail = useAsync(() => (open ? api(`/runs/${open}`) : Promise.resolve(null)), [open])
  const t = data?.totals

  return (
    <div className="max-w-6xl">
      <PageHeader title="Inspector" sub="Every step the tool ran: which writer (model or template), what it was given, how long it took, and whether the checks passed. This is the cost ledger; money cost is zero, so the budget is time and tokens." />
      {t && (
        <div className="mb-5 grid grid-cols-2 gap-3 md:grid-cols-4">
          <Stat label="Runs" value={t.runs} />
          <Stat label="Seconds" value={t.seconds ?? 0} />
          <Stat label="Tokens in / out" value={`${t.tokens_in ?? 0} / ${t.tokens_out ?? 0}`} />
          <Stat label="Template runs" value={t.deterministic ?? 0} hint="no model time spent" />
        </div>
      )}

      {trace.data && (
        <Card className="mb-5" title={`Trace for draft ${draftId}`}>
          <ol className="space-y-4">
            {trace.data.revisions.map((r: any) => (
              <li key={r.id} className="rounded-md border border-line p-3">
                <div className="mb-1 flex flex-wrap items-center gap-2 text-[12.5px]">
                  <strong>rev {r.rev}</strong><Badge>{r.origin.replace('_', ' ')}</Badge>
                  <Badge tone={r.report.ok ? 'good' : 'bad'}>{r.report.ok ? 'checks passed' : `${r.report.errors?.length} errors`}</Badge>
                  <span className="text-faint">profile v{r.profile_version_id} · {r.created_at} · hash {r.body_hash}</span>
                </div>
                <pre className="whitespace-pre-wrap rounded bg-sunken p-2 font-mono text-[12px]">{r.subject}{'\n\n'}{r.body}</pre>
                <div className="mt-2 text-[12px] text-muted">Facts given to the writer: {r.claims.map((c: any) => c.id).join(', ')}</div>
                {r.run && <div className="mt-1 text-[12px] text-muted">Run #{r.run.id}: {r.run.model} · depth {r.run.depth} · {r.run.seconds}s · {r.run.note}</div>}
              </li>
            ))}
          </ol>
        </Card>
      )}

      <div className="overflow-x-auto rounded-lg border border-line bg-surface">
        <table className="w-full min-w-[720px] text-left text-[13px]">
          <thead className="border-b border-line text-[11.5px] uppercase tracking-wide text-faint">
            <tr><th className="px-4 py-2">#</th><th className="px-2 py-2">Step</th><th className="px-2 py-2">For</th><th className="px-2 py-2">Writer</th><th className="px-2 py-2">Depth</th><th className="px-2 py-2 text-right">Seconds</th><th className="px-2 py-2 text-right">Tokens</th><th className="px-4 py-2">Note</th></tr>
          </thead>
          <tbody>
            {(data?.runs ?? []).map((r: any) => (
              <tr key={r.id} onClick={() => setOpen(open === r.id ? null : r.id)} className={cx('cursor-pointer border-b border-line last:border-0 hover:bg-sunken', open === r.id && 'bg-accent-soft')}>
                <td className="px-4 py-2 tabular-nums text-faint">{r.id}</td>
                <td className="px-2 py-2">{r.step}</td>
                <td className="px-2 py-2">{r.name ?? '–'}</td>
                <td className="px-2 py-2"><Badge tone={r.model === 'deterministic' ? 'neutral' : 'accent'}>{r.model}</Badge></td>
                <td className="px-2 py-2">{r.depth ?? '–'}</td>
                <td className="px-2 py-2 text-right tabular-nums">{r.seconds ?? '–'}</td>
                <td className="px-2 py-2 text-right tabular-nums">{r.tokens_in != null ? `${r.tokens_in}/${r.tokens_out}` : '–'}</td>
                <td className="max-w-[280px] truncate px-4 py-2 text-muted" title={r.note}>{r.note}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {detail.data && (
        <Card className="mt-4" title={`Run #${detail.data.id}`}>
          <h4 className="mb-1 text-[12px] font-semibold text-faint">Prompt or template</h4>
          <pre className="mb-3 max-h-64 overflow-auto whitespace-pre-wrap rounded bg-sunken p-2 font-mono text-[12px]">{detail.data.prompt}</pre>
          {detail.data.retrieved?.length > 0 && <>
            <h4 className="mb-1 text-[12px] font-semibold text-faint">Facts retrieved</h4>
            <ul className="mb-3 space-y-1 text-[12.5px]">{detail.data.retrieved.map((c: any) => <li key={c.id}><Badge>{c.id}</Badge> {c.phrasing}</li>)}</ul>
          </>}
          <h4 className="mb-1 text-[12px] font-semibold text-faint">Output</h4>
          <pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded bg-sunken p-2 font-mono text-[12px]">{detail.data.output}</pre>
        </Card>
      )}
    </div>
  )
}
