import { useEffect, useState } from 'react'
import { api, headcount, type Ranked } from '../api'
import { Initials } from '../avatar'
import { cx } from '../ui'
import Landing from './Landing'
import Onboard, { CvForm, type Parsed } from './Onboard'

const ONLINE = !['localhost', '127.0.0.1'].includes(window.location.hostname)

/** #home is always the landing page (with the CV form at the end). #founders is the ranked list once a profile exists. */
export default function Home({ view, go, hasProfile, onProfile, onLanding, onSettings }: { view: 'home' | 'founders'; go: (r: string) => void; hasProfile: boolean; onProfile: () => void; onLanding: (on: boolean) => void; onSettings: () => void }) {
  const [wizard, setWizard] = useState<{ parsed: Parsed | null } | null>(null)
  const bare = view === 'home'
  useEffect(() => { onLanding(bare); window.scrollTo(0, 0) }, [bare, wizard === null])
  useEffect(() => () => onLanding(false), [])

  if (bare && wizard) return <Onboard initial={wizard.parsed} onExit={() => setWizard(null)} onDone={() => { onProfile(); setWizard(null); go('founders') }} />
  if (bare) return <Landing online={ONLINE} hasProfile={hasProfile} onSettings={onSettings} onStart={() => setWizard({ parsed: null })} start={<StartCard onRead={(parsed) => setWizard({ parsed })} />} />
  return (
    <div className="mx-auto w-full max-w-[1040px] px-4 pb-24">
      <People go={go} onRedo={() => go('home')} />
    </div>
  )
}

/** Step one of getting started, right on the landing page. Once the CV is read, the rest opens full screen. */
function StartCard({ onRead }: { onRead: (p: Parsed) => void }) {
  return (
    <div className="rounded-[32px] border border-white/60 bg-surface/75 p-4 font-display shadow-[0_30px_80px_-40px_rgba(40,40,90,.45)] backdrop-blur-xl dark:border-line sm:p-8">
      <div className="mb-5 flex items-center gap-3">
        <div className="flex flex-1 gap-1.5">{[0, 1, 2, 3, 4].map((i) => <span key={i} className={cx('h-1 flex-1 rounded-full', i === 0 ? 'bg-ink' : 'bg-line')} />)}</div>
        <span className="text-[13px] tabular-nums text-muted">1 / 5</span>
      </div>
      <h3 className="font-serif text-[32px] leading-[1.1] md:text-[40px]">Drop in <em className="text-olive">your CV.</em></h3>
      <p className="mb-5 mt-1.5 text-[14.5px] text-muted">Then check what was read, pick what you want to work on and where, and meet your founders.</p>
      <CvForm onRead={onRead} />
    </div>
  )
}

function Hero({ title, sub }: { title: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <div className="pb-10 pt-12 text-center font-display md:pt-16">
      <h1 className="text-[40px] font-medium leading-[1.04] tracking-[-0.03em] md:text-[58px] [&_em]:font-serif [&_em]:font-normal [&_em]:tracking-[-0.01em] [&_em]:text-olive">{title}</h1>
      {sub && <p className="mx-auto mt-4 max-w-[540px] text-[16px] leading-relaxed text-muted">{sub}</p>}
    </div>
  )
}

// --- 3. who -----------------------------------------------------------------------------------------------------
const CONTACT: Record<string, { text: string; dot: string }> = {
  verified: { text: 'Email verified', dot: 'bg-good' },
  published_named: { text: 'Email published', dot: 'bg-good' },
  published_for_applicants: { text: 'Asked to be emailed', dot: 'bg-good' },
  // a catch-all server accepts every address, so the check proves nothing about this one
  catch_all: { text: 'Catch-all, unproven', dot: 'bg-warn' },
  pattern_supported: { text: 'Company pattern, unchecked', dot: 'bg-warn' },
  pattern_guess: { text: 'Email guessed', dot: 'bg-faint' },
  unknown: { text: 'Email unchecked', dot: 'bg-faint' },
  invalid: { text: 'Address rejected', dot: 'bg-bad' },
}

function Contact({ label }: { label: string }) {
  const c = CONTACT[label]
  if (!c) return null
  return <span className="inline-flex items-center gap-1.5 text-[12.5px] text-muted"><span aria-hidden className={cx('size-1.5 rounded-full', c.dot)} />{c.text}</span>
}

function Score({ n, big = false }: { n: number; big?: boolean }) {
  return (
    <span className={cx('ticket inline-flex shrink-0 items-baseline justify-center bg-lime-soft font-display font-medium tracking-[-0.03em] text-olive-deep', big ? 'px-5 py-2 text-[30px] [--notch:7px]' : 'w-[50px] py-1.5 text-[18px] [--notch:4px]')}>
      {n}{big ? <span className="ml-0.5 text-[13px] font-normal tracking-normal opacity-60">/100</span> : <span className="sr-only"> out of 100</span>}
    </span>
  )
}

function People({ go, onRedo }: { go: (r: string) => void; onRedo: () => void }) {
  const [people, setPeople] = useState<Ranked[] | null>(null)
  const [missing, setMissing] = useState(false)
  const [n, setN] = useState(12)
  useEffect(() => { api<{ people: Ranked[] }>('/people').then((r) => setPeople(r.people)).catch(() => setMissing(true)) }, [])
  const top = (people ?? []).slice(0, 3)
  const rest = (people ?? []).slice(3, n)
  const why = (p: Ranked) => p.reasons[0]?.reason ?? p.one_liner
  return (
    <div className="font-display">
      <Hero title={<>Founders who’d <em>get you.</em></>}
        sub={people ? `${headcount(people)}, ranked by what you really share. Open one and ieys reads their product, then drafts a pitch.` : 'Ranked by what you really share.'} />

      {!people && !missing && <p className="text-center text-muted">Ranking founders…</p>}
      {missing && <p className="text-center text-muted">No profile yet. <a href="#home" className="text-ink underline underline-offset-4">Start with your CV</a> and your founders show up here.</p>}

      {top.length > 0 && (
        <ol className="grid gap-4 md:grid-cols-3">
          {top.map((p, i) => (
            <li key={p.person_id}>
              <button onClick={() => go(`write/${p.person_id}`)}
                className="group flex h-full w-full flex-col rounded-[26px] border border-line bg-surface p-5 text-left transition hover:-translate-y-0.5 hover:border-olive hover:shadow-[0_24px_50px_-30px_rgba(40,40,90,.5)]">
                <span className="flex items-start justify-between">
                  <Initials name={p.name} size={48} />
                  <Score n={p.score} big />
                </span>
                <span className="mt-4 text-[13px] text-faint">Match {i + 1}</span>
                <span className="mt-0.5 text-[20px] font-medium leading-tight tracking-[-0.015em]">{p.name}</span>
                <span className="text-[14px] text-muted">{p.role ? `${p.role}, ` : ''}{p.company}{p.city ? ` in ${p.city}` : ''}</span>
                <span className="mt-3 line-clamp-3 text-[14px] leading-relaxed text-ink/80">{why(p)}</span>
                <span className="mt-auto flex items-center justify-between pt-5">
                  <Contact label={p.contact.label} />
                  <span className="rounded-full bg-olive px-3.5 py-1.5 text-[13px] font-medium text-hero transition group-hover:bg-olive-deep">Write <span aria-hidden>→</span></span>
                </span>
              </button>
            </li>
          ))}
        </ol>
      )}

      {rest.length > 0 && (
        <>
          <h2 className="mb-3 mt-12 text-[22px] font-medium tracking-[-0.015em]">More founders</h2>
          <ol className="divide-y divide-line overflow-hidden rounded-[26px] border border-line bg-surface">
            {rest.map((p) => (
              <li key={p.person_id}>
                <button onClick={() => go(`write/${p.person_id}`)} className="group flex w-full items-center gap-3.5 px-4 py-3.5 text-left transition hover:bg-lime-soft/50 sm:px-5">
                  <Score n={p.score} />
                  <Initials name={p.name} size={36} className="hidden sm:inline-grid" />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[15px] font-medium">{p.name} <span className="font-normal text-muted">at {p.company}</span></span>
                    <span className="block truncate text-[13px] text-muted">{why(p)}</span>
                  </span>
                  <span className="hidden shrink-0 md:block"><Contact label={p.contact.label} /></span>
                  <span aria-hidden className="shrink-0 text-[18px] text-faint transition group-hover:translate-x-0.5 group-hover:text-olive">→</span>
                </button>
              </li>
            ))}
          </ol>
        </>
      )}

      <div className="mt-6 flex flex-wrap items-center justify-between gap-3 text-[14px]">
        <button onClick={onRedo} className="text-muted hover:text-ink">← Upload a new CV</button>
        {people && n < people.length && (
          <button onClick={() => setN(n + 12)} className="rounded-full border border-line bg-surface px-4 py-2 text-ink transition hover:border-olive">Show {Math.min(12, people.length - n)} more</button>
        )}
      </div>
    </div>
  )
}
