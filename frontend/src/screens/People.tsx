import { useEffect, useMemo, useState } from 'react'
import { api, CONTACT_LABEL, headcount, THEMES, type Ranked } from '../api'
import { PageHeader } from '../App'
import { Badge, Button, Card, ContactBadge, cx, Empty, ExtLink, ReasonChip, ScoreBreakdown, ScorePill, Spinner, useAsync } from '../ui'

const input = 'rounded-md border border-line bg-surface px-2.5 py-1.5 text-[13px] focus:border-accent focus:outline-none'

export default function People({ go, open }: { go: (r: string) => void; open?: number }) {
  const [q, setQ] = useState('')
  const [debounced, setDebounced] = useState('')
  const [theme, setTheme] = useState('')
  const [contact, setContact] = useState('')
  const [minScore, setMinScore] = useState(0)
  const [busy, setBusy] = useState<number | null>(null)
  useEffect(() => { const t = setTimeout(() => setDebounced(q), 250); return () => clearTimeout(t) }, [q])
  const params = new URLSearchParams({ q: debounced, theme, contact, min_score: String(minScore) })
  const { data, error, loading } = useAsync(() => api(`/people?${params}`), [debounced, theme, contact, minScore])

  async function draft(p: Ranked) {
    if (p.draft_id) return go(`emails/${p.draft_id}`)
    setBusy(p.person_id)
    try {
      const d = await api('/drafts', { method: 'POST', json: { person_id: p.person_id } })
      go(`emails/${d.id}`)
    } finally { setBusy(null) }
  }

  if (error?.includes('confirm')) return <Empty title="Confirm your background first">The ranking compares people with your confirmed facts. <a className="text-accent underline" href="#background">Go to Background</a>.</Empty>
  const people: Ranked[] = data?.people ?? []
  const companies = new Set(people.map((p) => p.company)).size

  return (
    <div className={cx('max-w-6xl', !!open && 'lg:pr-[440px]')}>
      <PageHeader title="People to write to"
        sub={<>Founders of Indian startups from your own database, ranked by what you share with them. Click a reason to see the source on both sides; click the score for the breakdown.</>} />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <input className={cx(input, 'w-64')} placeholder="Search companies, founders, bios" value={q} onChange={(e) => setQ(e.target.value)} aria-label="search" />
        <select className={input} value={theme} onChange={(e) => setTheme(e.target.value)} aria-label="theme">
          <option value="">All areas</option>{THEMES.map((t) => <option key={t}>{t}</option>)}
        </select>
        <select className={input} value={contact} onChange={(e) => setContact(e.target.value)} aria-label="contact status">
          <option value="">Any contact status</option>{Object.entries(CONTACT_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <label className="flex items-center gap-2 text-[12.5px] text-muted">Min score
          <input type="range" min={0} max={80} step={5} value={minScore} onChange={(e) => setMinScore(Number(e.target.value))} />
          <span className="w-6 tabular-nums">{minScore}</span>
        </label>
        <span className="ml-auto text-[12.5px] text-muted">{loading ? <Spinner /> : `${headcount(people)} at ${companies} startups`}</span>
      </div>

      {!loading && !people.length && <Empty title="Nobody matches these filters">Clear a filter or lower the minimum score.</Empty>}

      <ol className="space-y-2">
        {people.map((p) => (
          <li key={p.person_id}
            className={cx('rounded-lg border bg-surface transition', open === p.person_id ? 'border-accent' : 'border-line hover:border-faint')}>
            <div className="flex flex-wrap items-start gap-x-4 gap-y-2 px-4 py-3">
              <span className="w-6 pt-0.5 text-right text-[12px] tabular-nums text-faint">{p.rank}</span>
              <button className="min-w-0 flex-1 text-left" onClick={() => go(`people/${p.person_id}`)}>
                <div className="flex flex-wrap items-baseline gap-x-2">
                  <span className="font-semibold">{p.name}</span>
                  <span className="text-muted">{p.role}</span>
                  <span className="text-muted">·</span>
                  <span className="font-medium">{p.company}</span>
                  {p.city && <span className="text-[12px] text-faint">{p.city}</span>}
                </div>
                <div className="mt-0.5 truncate text-[12.5px] text-muted">{p.one_liner}</div>
              </button>
              <div className="flex items-center gap-3">
                <ContactBadge label={p.contact.label} reason={p.contact.reason} />
                <ScorePill score={p.score} components={p.components} unknowns={p.unknowns} />
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-1.5 border-t border-line px-4 py-2 pl-14">
              {p.reasons.length ? p.reasons.map((c) => <ReasonChip key={c.key} c={c} />) : <span className="text-[12px] text-faint">Nothing in common found in our facts</span>}
              <span className="ml-auto flex items-center gap-2">
                {p.plan.depth === 'skip' && <Badge tone="warn" title={p.plan.why}>planner: skip</Badge>}
                <Button variant="ghost" onClick={() => go(`people/${p.person_id}`)}>Profile</Button>
                <Button variant={p.draft_id ? 'secondary' : 'primary'} disabled={busy === p.person_id} onClick={() => draft(p)}>
                  {busy === p.person_id ? <><Spinner /> Writing…</> : p.draft_id ? 'Open draft' : 'Draft email'}
                </Button>
              </span>
            </div>
          </li>
        ))}
      </ol>
      {open && <ProfilePanel id={open} onClose={() => go('people')} onDraft={(pid, did) => did ? go(`emails/${did}`) : draft({ person_id: pid } as Ranked)} />}
    </div>
  )
}

function ProfilePanel({ id, onClose, onDraft }: { id: number; onClose: () => void; onDraft: (pid: number, did?: number) => void }) {
  const { data, loading } = useAsync(() => api(`/people/${id}`), [id])
  const p = data?.person, s = data?.startup
  const factsAboutHim = useMemo(() => (data?.founder_facts ?? []).filter((f: any) => f.kind !== 'founder_bio'), [data])
  return (
    <aside className="fixed inset-0 z-40 overflow-y-auto border-l border-line bg-bg md:left-auto md:w-[430px] md:shadow-xl" role="dialog" aria-label="founder profile">
      <div className="sticky top-0 z-10 flex items-center justify-between border-b border-line bg-surface px-4 py-2.5">
        <span className="text-[12px] font-semibold uppercase tracking-wide text-faint">Profile</span>
        <Button variant="ghost" onClick={onClose} aria-label="close">Close</Button>
      </div>
      {loading || !p ? <div className="p-6"><Spinner /></div> : (
        <div className="space-y-4 p-4">
          <div>
            <h2 className="text-lg font-semibold">{p.name}</h2>
            <p className="text-muted">{p.role} at <span className="font-medium text-ink">{s.name}</span>{s.city && ` · ${s.city}`}</p>
            <div className="mt-2 flex flex-wrap gap-3 text-[12.5px]">
              {p.linkedin_url && <ExtLink href={p.linkedin_url}>LinkedIn</ExtLink>}
              {p.twitter_url && <ExtLink href={p.twitter_url}>X</ExtLink>}
              {s.website && <ExtLink href={s.website}>{s.domain}</ExtLink>}
            </div>
            <p className="mt-1 text-[11.5px] text-faint">Profile links are shown for you to open; the tool never fetches LinkedIn.</p>
            <Button className="mt-3 w-full" variant="primary" onClick={() => onDraft(p.id, data.draft_id)}>{data.draft_id ? 'Open draft' : 'Draft email'}</Button>
          </div>

          <Card title="Background">
            {p.bio ? <blockquote className="text-[13px]">“{p.bio}”</blockquote> : <p className="text-muted">No public bio on the pages we read.</p>}
            {p.confirm_url && <p className="mt-1.5 text-[12px] text-faint">Source: <ExtLink href={p.confirm_url} /></p>}
            <dl className="mt-3 grid grid-cols-[110px_1fr] gap-y-1.5 text-[13px]">
              <dt className="text-muted">Education</dt><dd>{p.education.length ? p.education.join(', ') : <span className="text-faint">unknown</span>}</dd>
              <dt className="text-muted">Earlier work</dt><dd>{p.past_companies.length ? p.past_companies.join(', ') : <span className="text-faint">unknown</span>}</dd>
              {data.colleagues.length > 0 && <><dt className="text-muted">Co-founders</dt><dd>{data.colleagues.map((c: any) => c.name).join(', ')}</dd></>}
            </dl>
          </Card>

          <Card title="The company">
            <p className="font-medium">{s.one_liner}</p>
            {s.description && s.description !== s.one_liner && <p className="mt-1.5 text-[13px] text-muted">{s.description.slice(0, 420)}{s.description.length > 420 && '…'}</p>}
            <div className="mt-2 flex flex-wrap gap-1">{s.themes.map((t: string) => <Badge key={t}>{t}</Badge>)}</div>
            <dl className="mt-3 grid grid-cols-[110px_1fr] gap-y-1.5 text-[13px]">
              <dt className="text-muted">Team</dt><dd>{s.team_size ?? <span className="text-faint">unknown</span>}</dd>
              <dt className="text-muted">Batch</dt><dd>{s.batch ?? '–'}</dd>
              <dt className="text-muted">Pay signal</dt><dd>{s.pay_signal ?? <span className="text-faint">not stated</span>}</dd>
              <dt className="text-muted">Why I'd join</dt><dd>{s.why_i_want_this}</dd>
            </dl>
            <p className="mt-2 text-[11.5px] text-faint">{s.source_note}</p>
          </Card>

          <Card title="Contact route">
            {data.contact.candidates?.length ? (
              <ul className="space-y-2.5">
                {data.contact.candidates.map((c: any) => (
                  <li key={c.id} className="text-[13px]">
                    <div className="flex flex-wrap items-center gap-2">
                      <code className="font-mono text-[12.5px]">{c.address}</code>
                      <Badge tone={c.status === 'verified' ? 'good' : c.status === 'catch_all' ? 'warn' : c.status === 'invalid' ? 'bad' : 'neutral'}>{c.status ?? 'not checked'}</Badge>
                    </div>
                    <div className="text-[12px] text-muted">Found by: {c.method.replace('_', ' ')}{c.pattern && ` (${c.pattern}@)`}{c.source_url && <> · <ExtLink href={c.source_url}>where</ExtLink></>}</div>
                    {c.reason && <div className="text-[12px] text-faint">Check: {c.reason}{c.provider && ` · mail by ${c.provider}`}</div>}
                  </li>
                ))}
              </ul>
            ) : <p className="text-muted">No candidate address.</p>}
            {data.role_inboxes.length > 0 && (
              <p className="mt-3 text-[12px] text-muted">Shared inboxes on the site (down-ranked, not a person): {data.role_inboxes.map((r: any) => r.address).join(', ')}</p>
            )}
            <p className="mt-2 text-[11.5px] text-faint">Addresses the company did not publish are masked in the shared database. Nothing is ever sent to them from this tool.</p>
          </Card>

          <Card title="Facts an email may use">
            <h4 className="mb-1.5 text-[11.5px] font-semibold uppercase tracking-wide text-faint">About the company</h4>
            <FactList facts={data.company_facts} />
            <h4 className="mb-1.5 mt-4 text-[11.5px] font-semibold uppercase tracking-wide text-faint">About {p.name.split(' ')[0]}</h4>
            {factsAboutHim.length ? <FactList facts={factsAboutHim} /> : <p className="text-[12.5px] text-muted">Only the bio above. A company fact is not evidence of what the founder personally built.</p>}
          </Card>

          {data.ranking && (
            <Card title={`Match score ${data.ranking.score} / 100`}>
              <ScoreBreakdown components={data.ranking.components} unknowns={data.ranking.unknowns} />
              <p className="mt-3 text-[12px] text-muted">Planner: <strong>{data.ranking.plan.depth}</strong>, {data.ranking.plan.why}</p>
            </Card>
          )}
        </div>
      )}
    </aside>
  )
}

function FactList({ facts }: { facts: any[] }) {
  return (
    <ul className="space-y-2">
      {facts.map((f) => (
        <li key={f.id} className="text-[13px]">
          <span>{f.text}</span>
          <span className="ml-1.5 text-[11.5px] text-faint">{f.kind.replace('_', ' ')}{f.source_url && <> · <ExtLink href={f.source_url}>source</ExtLink></>}</span>
        </li>
      ))}
    </ul>
  )
}
