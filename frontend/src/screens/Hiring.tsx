import { api } from '../api'
import { Initials, STATUS_TONE } from '../avatar'
import { cx, useAsync } from '../ui'

/** Companies hiring in India right now, from HN "Who is hiring?" posts. Each email is one the poster published for applicants. */
export function HiringNow() {
  const { data } = useAsync(() => api<any>('/hiring'), [])
  if (!data?.leads?.length) return null
  const c = data.counts
  return (
    <section className="mb-6 rounded-2xl border border-line bg-surface p-5">
      <div className="mb-1 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-serif text-[26px] leading-tight">Hiring in India now</h2>
        <span className="text-[12px] text-faint">{c.job_posts_read.toLocaleString()} HN job posts read · {data.threads.length} monthly threads · fetched {data.fetched}</span>
      </div>
      <p className="mb-4 max-w-[80ch] text-[13px] text-muted">
        From Hacker News “Who is hiring?” threads, through the public HN Search API. Each company wrote its own post, so an email here is one it asked applicants to use.
        {' '}{c.with_published_email} of {c.india_companies} published one. Job seekers, filled roles and {c.large_companies_left_out} large IT firms were left out.
      </p>
      <ul className="grid gap-2.5 md:grid-cols-2">
        {data.leads.map((l: any) => (
          <li key={l.hn_url} className="flex gap-3 rounded-xl border border-line p-3.5">
            <Initials name={l.company} size={34} />
            <div className="min-w-0 flex-1">
              <div className="flex items-baseline justify-between gap-2">
                <span className="truncate text-[14px] font-medium">{l.site ? <a href={l.site} target="_blank" rel="noreferrer" className="hover:underline">{l.company}</a> : l.company}</span>
                <a href={l.hn_url} target="_blank" rel="noreferrer" className="shrink-0 text-[11.5px] text-faint underline underline-offset-2 hover:text-ink">post · {l.posted}</a>
              </div>
              {l.roles.length > 0 && <div className="truncate text-[12.5px] text-muted" title={l.roles.join(' · ')}>{l.roles.join(' · ')}</div>}
              <div className="mt-1.5 flex flex-wrap gap-1">
                {l.location.slice(0, 2).map((x: string) => <span key={x} className="max-w-[220px] truncate rounded-full bg-them-soft px-2 py-0.5 text-[11px] text-them" title={x}>{x}</span>)}
                {l.fit.slice(0, 3).map((t: string) => <span key={t} className="rounded-full bg-plum-soft px-2 py-0.5 text-[11px] text-plum">{t}</span>)}
                {l.months.length > 1 && <span className="rounded-full bg-accent-soft px-2 py-0.5 text-[11px]">posted {l.months.length} months</span>}
              </div>
              {l.emails.length > 0 && (
                <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px]">
                  {l.emails.map((e: string) => {
                    const st = l.email_checks?.[e]?.status
                    return (
                      <span key={e} className="inline-flex items-center gap-1.5">
                        <span className="font-mono text-[11.5px]">{e}</span>
                        {st && <span className={cx('rounded-full px-1.5 py-px text-[10.5px] font-medium', STATUS_TONE[st] ?? 'bg-sunken text-muted')} title={l.email_checks[e].reason}>{st.replace('_', '-')}</span>}
                      </span>
                    )
                  })}
                </div>
              )}
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}
