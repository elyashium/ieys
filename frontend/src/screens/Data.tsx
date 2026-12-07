import { api } from '../api'
import { PageHeader } from '../App'
import { Badge, Card, ExtLink, Stat, useAsync } from '../ui'
import { HiringNow } from './Hiring'

export default function Data() {
  const { data } = useAsync(() => api('/data'), [])
  const s = data?.summary
  return (
    <div className="max-w-6xl">
      <PageHeader title="Database and email study" sub="The startups this tool recommends from, where each row came from, and what happened when we tried to find and check every confirmed founder's address on a real sample. No message was sent to anyone." />
      <HiringNow />
      {s && (
        <>
          <div className="mb-3 grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label="Startups in cohort" value={s.startups_in_cohort} hint={`${data.startups.length} in the database`} />
            <Stat label="Founders" value={s.founders_in_cohort} hint={`${s.founders_with_public_bio} with a public bio`} />
            <Stat label="Verified mailbox" value={s.best_status_per_founder.verified ?? 0} hint="accepted, random address rejected" />
            <Stat label="Seconds per address" value={s.seconds.per_address} hint={`${s.discovery.candidate_addresses_checked} addresses checked`} />
          </div>
          <div className="mb-6 grid gap-3 md:grid-cols-3">
            <Card title="How addresses were found">
              <Row k="Published by the company" v={s.discovery.published_named} />
              <Row k="Pattern from published staff address" v={s.discovery.pattern_supported} />
              <Row k="Pattern guess only" v={s.discovery.pattern_guess_only} />
              <Row k="Shared inboxes found (not people)" v={s.discovery.role_inboxes_found} />
            </Card>
            <Card title="What the checks established">
              {Object.entries(s.best_status_per_founder).map(([k, v]) => <Row key={k} k={k.replace('_', ' ')} v={v as number} />)}
              <p className="mt-2 text-[12px] text-faint">Best result per founder. “catch all” means the server accepts any address, so nothing is proven.</p>
            </Card>
            <Card title="Domains">
              <Row k="MX valid" v={`${s.domains.mx_valid} / ${s.domains.total}`} />
              <Row k="Catch-all" v={s.domains.catch_all} />
              <Row k="Not catch-all" v={s.domains.not_catch_all} />
              <Row k="Mail providers" v={Object.entries(s.domains.providers).map(([k, v]) => `${k} ${v}`).join(', ')} />
              {Object.keys(s.unknown_reasons).length > 0 && <p className="mt-2 text-[12px] text-muted">Unknown because: {Object.entries(s.unknown_reasons).map(([k, v]) => `${k} (${v})`).join('; ')}</p>}
              <p className="mt-2 text-[12px] text-faint">Port 25: {s.port25}. Study ran {data.ran_at}.</p>
            </Card>
          </div>
        </>
      )}
      <div className="overflow-x-auto rounded-lg border border-line bg-surface">
        <table className="w-full min-w-[900px] text-left text-[13px]">
          <thead className="border-b border-line text-[11.5px] uppercase tracking-wide text-faint">
            <tr><th className="px-4 py-2">Startup</th><th className="px-2 py-2">City · team</th><th className="px-2 py-2">Founders</th><th className="px-2 py-2">Why I'd join</th><th className="px-4 py-2">Source</th></tr>
          </thead>
          <tbody>
            {(data?.startups ?? []).map((st: any) => (
              <tr key={st.id} className="border-b border-line align-top last:border-0">
                <td className="px-4 py-2.5"><div className="font-medium">{st.name}</div><div className="max-w-xs text-[12px] text-muted">{st.one_liner}</div><div className="mt-1 flex flex-wrap gap-1">{st.themes.slice(0, 4).map((t: string) => <Badge key={t}>{t}</Badge>)}</div></td>
                <td className="px-2 py-2.5 text-muted">{st.city ?? '–'}<div>{st.team_size ? `${st.team_size} people` : 'size unknown'}</div>{st.batch && <div className="text-[12px] text-faint">YC {st.batch}</div>}</td>
                <td className="px-2 py-2.5">{st.confirmed}/{st.founders}{st.confirmed < st.founders && <div className="text-[11.5px] text-warn">{st.founders - st.confirmed} not confirmed</div>}</td>
                <td className="max-w-xs px-2 py-2.5 text-muted">{st.why_i_want_this}</td>
                <td className="px-4 py-2.5 text-[12px]"><ExtLink href={st.source_url}>{st.discovery.startsWith('yc') ? 'YC page' : 'company site'}</ExtLink><div className="mt-0.5 max-w-[220px] text-faint">{st.source_note}</div></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return <div className="flex justify-between gap-3 border-b border-line py-1.5 text-[13px] last:border-0"><span className="text-muted first-letter:uppercase">{k}</span><span className="font-semibold tabular-nums">{v}</span></div>
}
