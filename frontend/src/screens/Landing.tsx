import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Eyes, Wordmark } from '../brand'
import { Landscape, MeadowFade } from './Scenery'

export { Landscape }

/**
 * The first screen for someone with no profile yet. The landscape, clouds and glass tiles are drawn here in SVG
 * and CSS (no images), and every colour comes from tokens so dark mode turns it into dusk.
 * Numbers are real counts from the committed data: data/seed.db, data/email_study.json, data/hn_leads.json.
 */

const STATS = [
  { n: '76', label: 'startups', note: '63 researched by hand, 13 hiring right now' },
  { n: '104', label: 'founders', note: 'each with a public bio or source page, plus 13 hiring contacts' },
  { n: '3,302', label: 'job posts read', note: "from a year of Hacker News' monthly hiring threads" },
  { n: '202', label: 'addresses checked', note: 'over SMTP, without sending a single email' },
]

const SOURCES = ["YC's company directory", 'Hacker News hiring threads', "each startup's own site", 'public GitHub profiles']

const STEPS = [
  { n: '1', tone: 'text-olive-deep', title: 'It reads you', body: 'Upload your CV and link your GitHub or site. You see every fact it pulled next to the line it came from, and you set your part in each project.' },
  { n: '2', tone: 'text-olive', title: 'It reads them', body: "For each founder it reads the startup's own pages and writes a short brief with links. It finds the likeliest email and tells you how sure it is." },
  { n: '3', tone: 'text-lime', title: 'It writes one pitch', body: 'A short email offering one small thing you could build for them, backed by a project you did. Every sentence points to its source.' },
]

/**
 * Scroll motion: each cloud slides in from its side as its section comes up the screen, then rises and parts as
 * the section leaves. Glass tiles float up faster than the page. Blocks marked .reveal fade up once they reach the lower tenth of the screen.
 * Nothing moves for prefers-reduced-motion, and everything is visible without JS.
 */
function useScrollFx(root: React.RefObject<HTMLDivElement | null>) {
  useEffect(() => {
    const el = root.current
    if (!el || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return
    el.classList.add('fx')
    let raf = 0
    const tick = () => {
      raf = 0
      // query each frame: sections swap their markup (the steps pin on desktop), so cached nodes go stale
      const clouds = [...el.querySelectorAll<HTMLElement>('[data-cloud]')]
      const tiles = [...el.querySelectorAll<HTMLElement>('[data-rise]')]
      const reveals = [...el.querySelectorAll<HTMLElement>('.reveal:not(.in)')]
      const vh = window.innerHeight
      for (const c of clouds) {
        const parent = c.parentElement
        if (!parent) continue
        const top = parent.getBoundingClientRect().top
        const p = (vh - top) / vh                      // 0: section just below the fold, 1: section top at the top
        const dir = c.dataset.cloud === 'right' ? 1 : -1
        const enter = Math.max(0, Math.min(1, 1 - p))  // 1 = still off to the side
        const leave = Math.max(0, p - 1)               // grows as the section scrolls away
        const x = dir * (enter * 38 + leave * 22)
        const y = -Math.max(0, p) * 70
        c.style.transform = `translate3d(${x.toFixed(2)}vw, ${y.toFixed(1)}px, 0) scale(${(1 + leave * 0.12).toFixed(3)})`
        c.style.opacity = String(Math.max(0, Math.min(1, p * 1.6)))
      }
      for (const r of reveals) if (r.getBoundingClientRect().top < vh * 0.9) r.classList.add('in')
      const sy = window.scrollY
      for (const t of tiles) t.style.transform = `translate3d(0, ${(-sy * Number(t.dataset.rise)).toFixed(1)}px, 0)`
    }
    const on = () => { if (!raf) raf = requestAnimationFrame(tick) }
    tick()
    window.addEventListener('scroll', on, { passive: true })
    window.addEventListener('resize', on)
    return () => { window.removeEventListener('scroll', on); window.removeEventListener('resize', on); cancelAnimationFrame(raf) }
  }, [])
}

export default function Landing({ start, online, hasProfile, onSettings, onStart }: { start: ReactNode; online: boolean; hasProfile: boolean; onSettings: () => void; onStart: () => void }) {
  const toStart = onStart
  const root = useRef<HTMLDivElement>(null)
  useScrollFx(root)
  return (
    <div ref={root} className="overflow-x-clip bg-hero font-display text-ink">
      {/* the nav stays at the top while you scroll; it takes no space, the hero leaves room for it */}
      <div className="pointer-events-none sticky top-0 z-50 flex h-0 items-start justify-center overflow-visible px-3 pt-5">
          <PillNav className="rise pointer-events-auto">
            <NavLink href="#chat">Chat</NavLink>
            <NavLink href="#tracker">Tracker</NavLink>
            {hasProfile
              ? <a href="#founders" className={OLIVE_SM}>Your founders</a>
              : <button onClick={toStart} className={OLIVE_SM}>Start with your CV</button>}
          </PillNav>
      </div>
      {/* hero */}
      <section className="relative flex min-h-[min(100svh,980px)] flex-col items-center overflow-hidden bg-[linear-gradient(var(--hero)_30%,var(--sky)_62%,var(--hero)_94%)]">
        <Cloud className="absolute -left-16 top-2 w-[300px] md:-left-10 md:w-[420px]" />
        <Cloud flip className="absolute -right-20 top-16 w-[280px] md:-right-12 md:top-6 md:w-[400px]" />

        <div aria-hidden className="h-[48px] shrink-0" />

        <div className="relative z-10 mt-20 max-w-[860px] px-4 text-center md:mt-28">
          <h1 className="rise text-[42px] font-medium leading-[1.04] tracking-[-0.03em] [animation-delay:.08s] sm:text-[56px] md:text-[72px]">
            Cold emails to founders,<br />
            <span className="font-serif text-[1.08em] font-normal italic tracking-[-0.01em] text-olive">with receipts.</span>
          </h1>
          <p className="rise mx-auto mt-5 max-w-[560px] text-[16.5px] leading-relaxed text-muted [animation-delay:.16s] md:text-[18px]">
            Drop your CV. ieys finds Indian startup founders you share real work with, reads what they are building, and drafts a short pitch where every line has a source.
          </p>
          <div className="rise mt-7 flex flex-wrap items-center justify-center gap-3 [animation-delay:.24s]">
            {hasProfile && <a href="#founders" className="rounded-full bg-olive px-6 py-3 text-[15px] font-medium text-hero shadow-[0_10px_30px_-12px_var(--olive)] transition hover:bg-olive-deep">See your founders</a>}
            <button onClick={toStart} className={hasProfile ? 'rounded-full border border-line bg-surface/70 px-6 py-3 text-[15px] text-ink backdrop-blur transition hover:border-ink' : 'rounded-full bg-olive px-6 py-3 text-[15px] font-medium text-hero shadow-[0_10px_30px_-12px_var(--olive)] transition hover:bg-olive-deep'}>{hasProfile ? 'Upload a new CV' : 'Start with your CV'}</button>
          </div>
        </div>

        <div className="pointer-events-none relative mt-auto w-full">
          <div className="relative">
            <Landscape />
            <Tiles />
          </div>
          <MeadowFade className="h-[200px] sm:h-[260px] lg:h-[max(300px,15vw)]" />
        </div>
      </section>

      {/* numbers */}
      <section className="relative mx-auto max-w-[1120px] px-4 pb-10 pt-6 md:pt-10">
        <Cloud flip className="absolute -right-40 -top-10 hidden w-[380px] opacity-80 lg:block" />
        <h2 className="reveal mx-auto max-w-[720px] text-center text-[30px] font-medium leading-[1.1] tracking-[-0.02em] md:text-[42px]">
          A small list, checked by hand, instead of ten thousand scraped rows.
        </h2>
        <ul className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {STATS.map((s, i) => (
            <li key={s.label} style={{ transitionDelay: `${i * 90}ms` }} className={`reveal ticket relative px-7 py-6 ${i % 2 ? 'bg-lime text-olive-deep dark:text-hero' : 'bg-lime-soft text-olive-deep'}`}>
              <span aria-hidden className="absolute inset-y-4 right-[22%] border-r border-dashed border-current opacity-25" />
              <p className="text-[44px] font-medium leading-none tracking-[-0.03em]">{s.n}</p>
              <p className="mt-2 text-[15px] font-medium">{s.label}</p>
              <p className="mt-1 max-w-[80%] text-[13px] leading-snug opacity-75">{s.note}</p>
            </li>
          ))}
        </ul>
        <div className="reveal mt-12 text-center">
          <p className="text-[14px] text-muted">Founders and facts come only from</p>
          <ul className="mt-3 flex flex-wrap items-center justify-center gap-x-8 gap-y-2">
            {SOURCES.map((s) => <li key={s} className="text-[18px] font-medium tracking-[-0.01em] text-faint md:text-[20px]">{s}</li>)}
          </ul>
          <p className="mt-3 text-[13px] text-faint">Never LinkedIn, Wellfound or Crunchbase. Their terms forbid it, so ieys doesn't touch them.</p>
        </div>
      </section>

      {/* steps: pinned on desktop, the numbers slide left and fold into columns as you scroll */}
      <Steps online={online} />

      {/* start: the form floats over a second, smaller valley */}
      <section id="start" className="relative scroll-mt-4 overflow-hidden bg-[linear-gradient(var(--hero),var(--sky))] pt-20 md:pt-28">
        <Cloud className="absolute -left-20 top-24 w-[280px] md:w-[400px]" />
        <Cloud flip className="absolute -right-16 top-8 w-[260px] md:w-[360px]" />
        <div className="relative z-10 mx-auto max-w-[800px] px-4">
          <div className="reveal mb-8 text-center">
            <h2 className="text-[38px] font-medium leading-[1.05] tracking-[-0.03em] md:text-[54px]">
              Start with <span className="font-serif font-normal italic tracking-[-0.01em] text-olive">your CV.</span>
            </h2>
            <p className="mx-auto mt-3 max-w-[460px] text-[15.5px] leading-relaxed text-muted">
              {online
                ? 'Free, no sign-up. It lives in a private workspace for this browser and is deleted after 2 days idle.'
                : 'Free and local. Your CV never leaves this machine.'}
            </p>
          </div>
          {start}
        </div>
        <div aria-hidden className="pointer-events-none relative -mt-24 md:-mt-36">
          <Landscape />
        </div>
      </section>

      <Footer onSettings={onSettings} ground />
    </div>
  )
}

const PROMISES = (online: boolean) => [online ? 'Online, it never sends email. You send from your own inbox.' : 'It sends only to your own test address.', 'It never opens LinkedIn.', 'It never invents a fact about you or them.']

function StepsIntro() {
  return (
    <div className="text-center">
      <span className="inline-block rounded-full bg-lime-soft px-3.5 py-1.5 text-[13.5px] font-medium text-olive-deep">You stay in the loop</span>
      <h2 className="mx-auto mt-5 max-w-[620px] text-[34px] font-medium leading-[1.08] tracking-[-0.025em] md:text-[52px]">
        ieys drafts. You decide what goes out.
      </h2>
    </div>
  )
}

/**
 * Desktop: the section is three screens tall and its inner frame sticks to the viewport. Scroll position p runs
 * 0 to 2 (one unit per step). The active numeral sits large with its text beside it, the next one peeks in from
 * the right edge, and finished numerals slide left into narrow columns that clip them at a thin rule.
 * Phones and reduced motion get the plain stacked list.
 */
function Steps({ online }: { online: boolean }) {
  const [pinned, setPinned] = useState(false)
  const sec = useRef<HTMLElement>(null)
  const nums = useRef<(HTMLDivElement | null)[]>([])
  const texts = useRef<(HTMLDivElement | null)[]>([])
  const rules = useRef<(HTMLDivElement | null)[]>([])
  const puff = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const wide = window.matchMedia('(min-width: 768px)')
    const still = window.matchMedia('(prefers-reduced-motion: reduce)')
    const pick = () => setPinned(wide.matches && !still.matches)
    pick()
    wide.addEventListener('change', pick)
    return () => wide.removeEventListener('change', pick)
  }, [])

  useEffect(() => {
    if (!pinned) return
    let raf = 0
    const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v))
    const lerp = (a: number, b: number, t: number) => a + (b - a) * t
    const tick = () => {
      raf = 0
      const el = sec.current
      if (!el) return
      const r = el.getBoundingClientRect()
      const vh = window.innerHeight
      const W = el.clientWidth
      const t = clamp(-r.top / Math.max(1, r.height - vh), 0, 1)
      const p = clamp(t * 2.5 - 0.25, 0, 2)                          // a little hold at both ends
      const widths = nums.current.map((n) => (n?.firstElementChild as HTMLElement | null)?.offsetWidth ?? 0)
      const numW = Math.max(...widths)
      const L = W * 0.03
      const C = numW * 0.5                                           // a folded column
      const G = W * 0.05
      const active = (i: number) => L + i * C + G
      nums.current.forEach((n, i) => {
        if (!n) return
        const d = p - i
        const own = widths[i] || numW
        let x: number, w: number
        if (d >= 1) { x = L + i * C; w = C }
        else if (d >= 0) { const e = d * d * (3 - 2 * d); x = lerp(active(i), L + i * C, e); w = lerp(own, C, e) }
        else { x = active(i) + -d * (W - active(i) - own * 0.38); w = own }
        n.style.transform = `translate3d(${x.toFixed(1)}px,0,0)`
        n.style.width = `${w.toFixed(1)}px`
        const tx = texts.current[i]
        if (tx) {
          tx.style.transform = `translate3d(${(x + w + 28).toFixed(1)}px, ${(Math.abs(d) * 30).toFixed(1)}px, 0)`
          tx.style.opacity = String(clamp(1 - Math.abs(d) * 2.4, 0, 1))
        }
        const rule = rules.current[i]
        if (rule) { rule.style.transform = `translateX(${(L + (i + 1) * C).toFixed(1)}px)`; rule.style.opacity = String(clamp(d * 1.5, 0, 1)) }
      })
      if (puff.current) {
        const i = Math.round(p)
        puff.current.style.transform = `translate3d(${(active(i) + numW * 1.05 + (p - i) * -120).toFixed(1)}px, ${(-12 + Math.sin(p * 2.4) * 10).toFixed(1)}px, 0)`
      }
    }
    const on = () => { if (!raf) raf = requestAnimationFrame(tick) }
    tick()
    document.fonts?.ready.then(tick)
    window.addEventListener('scroll', on, { passive: true })
    window.addEventListener('resize', on)
    return () => { window.removeEventListener('scroll', on); window.removeEventListener('resize', on); cancelAnimationFrame(raf) }
  }, [pinned])

  if (!pinned) {
    return (
      <section id="how" className="relative scroll-mt-6 overflow-x-clip px-4 pb-20 pt-20">
        <Cloud className="absolute -left-24 top-10 w-[320px] opacity-90" />
        <div className="relative mx-auto max-w-[1120px]">
          <div className="reveal"><StepsIntro /></div>
          <ol className="mt-14 grid gap-12">
            {STEPS.map((s, i) => (
              <li key={s.n} style={{ transitionDelay: `${i * 140}ms` }} className="reveal flex items-end gap-4">
                <span aria-hidden className={`block shrink-0 text-[120px] font-semibold leading-[.8] tracking-[-0.06em] ${s.tone}`}>{s.n}</span>
                <div>
                  <h3 className="text-[22px] font-medium tracking-[-0.015em]"><span className="sr-only">Step {s.n}: </span>{s.title}</h3>
                  <p className="mt-2 max-w-[340px] text-[15px] leading-relaxed text-muted">{s.body}</p>
                </div>
              </li>
            ))}
          </ol>
          <Promises online={online} />
        </div>
      </section>
    )
  }

  return (
    <section id="how" ref={sec} className="relative h-[320vh] overflow-x-clip">
      <div className="sticky top-0 h-[100svh] overflow-hidden">
        <Cloud className="absolute -left-24 top-8 w-[460px] opacity-95" />
        <div aria-hidden className="absolute inset-y-[8%] left-[3%] border-l border-line" />
        {STEPS.map((_, i) => (
          <div key={i} aria-hidden ref={(e) => { rules.current[i] = e }} className="absolute inset-y-[8%] left-0 border-l border-line opacity-0" />
        ))}
        <div className="relative z-10 pt-[9vh]"><StepsIntro /></div>
        <div ref={puff} aria-hidden className="pointer-events-none absolute left-0 top-[44%] w-[260px]"><Cloud className="w-full" /></div>
        <ol className="absolute inset-x-0 bottom-[10vh] top-[42%]">
          {STEPS.map((s, i) => (
            <li key={s.n}>
              <div ref={(e) => { nums.current[i] = e }} aria-hidden className="absolute bottom-0 left-0 overflow-x-clip overflow-y-visible will-change-transform">
                <span className={`block w-max pr-[0.04em] font-semibold leading-[.8] tracking-[-0.06em] ${s.tone}`} style={{ fontSize: 'min(30vw, 46vh)' }}>{s.n}</span>
              </div>
              <div ref={(e) => { texts.current[i] = e }} className="absolute bottom-0 left-0 w-[min(380px,30vw)] will-change-transform">
                <h3 className="text-[28px] font-medium tracking-[-0.015em]"><span className="sr-only">Step {s.n}: </span>{s.title}</h3>
                <p className="mt-2 text-[15.5px] leading-relaxed text-muted">{s.body}</p>
              </div>
            </li>
          ))}
        </ol>
        <div className="absolute inset-x-0 bottom-[3vh] px-4"><Promises online={online} small /></div>
      </div>
    </section>
  )
}

function Promises({ online, small = false }: { online: boolean; small?: boolean }) {
  return (
    <ul className={`flex flex-wrap justify-center gap-2.5 text-[13.5px] ${small ? '' : 'mt-16'}`}>
      {PROMISES(online).map((t) => <li key={t} className="rounded-full border border-line bg-surface px-3.5 py-1.5 text-muted">{t}</li>)}
    </ul>
  )
}

/** A dark card: big eyes that follow the cursor on the left, the ways in on the right, a lime glow underneath. */
/** `ground`: sits right under the valley, so the gutter takes the meadow's colour and the two read as one. */
export function Footer({ onSettings, ground = false, workbench = false }: { onSettings: () => void; ground?: boolean; workbench?: boolean }) {
  const links: [string, string][] = [['#home', 'Home'], ['#founders', 'Your founders'], ['#chat', 'Chat'], ['#tracker', 'Tracker'],
    ...(workbench ? [['#people', 'Workbench'], ['#data', 'Data and email study']] as [string, string][] : [])]
  return (
    <footer className={`p-3 font-display sm:p-4 ${ground ? 'bg-[var(--meadow-dark)]' : ''}`}>
      <div className="relative overflow-hidden rounded-[32px] bg-foot px-6 py-10 text-foot-ink sm:px-10 md:py-14">
        <div aria-hidden className="pointer-events-none absolute inset-0 bg-[radial-gradient(70%_90%_at_30%_115%,var(--foot-glow),transparent_70%),radial-gradient(40%_60%_at_100%_100%,var(--foot-glow-2),transparent_70%)]" />
        <div className="relative grid items-center gap-10 md:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
          <div className="text-foot-ink [--paper:var(--foot)]">
            <Eyes size={640} className="h-auto w-full max-w-[640px]" />
            <p className="mt-4 font-hand text-[34px] leading-none md:text-[44px]">ieys</p>
          </div>
          <div className="flex flex-col gap-8 md:items-end md:text-right">
            <nav aria-label="Footer" className="flex flex-col gap-2.5 md:items-end">
              {links.map(([href, label]) => <a key={href} href={href} className="text-[24px] font-medium tracking-[-0.015em] transition hover:text-lime md:text-[28px]">{label}</a>)}
            </nav>
            <div className="space-y-1.5 text-[14px] text-foot-ink/70">
              <p>Free, no sign-up. It never sends an email for you.</p>
              <p className="flex flex-wrap gap-x-4 gap-y-1 md:justify-end">
                <button onClick={onSettings} className="underline-offset-4 hover:text-foot-ink hover:underline">Settings</button>
                <a href="https://github.com/elyashium/ieys" target="_blank" rel="noreferrer" className="underline-offset-4 hover:text-foot-ink hover:underline">Source on GitHub</a>
              </p>
            </div>
          </div>
        </div>
      </div>
    </footer>
  )
}

export const OLIVE_SM = 'rounded-full bg-olive px-4 py-2 text-[13.5px] font-medium text-hero transition hover:bg-olive-deep'

/** The floating pill nav: wordmark on the left, links and one olive action on the right. */
export function PillNav({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <nav className={`flex items-center gap-0.5 rounded-full border border-line bg-surface/85 py-1.5 pl-4 pr-1.5 font-display shadow-[0_6px_24px_-14px_rgba(0,0,0,.35)] backdrop-blur ${className}`}>
      <a href="#home" aria-label="ieys home" className="mr-2"><Wordmark size={20} /></a>
      {children}
      <ThemeToggle />
    </nav>
  )
}

/** Light by default. The choice is remembered in this browser; index.html applies it before the first paint. */
export function ThemeToggle({ className = '' }: { className?: string }) {
  const [dark, setDark] = useState(() => document.documentElement.dataset.theme === 'dark')
  const flip = () => {
    const next = !dark
    setDark(next)
    if (next) document.documentElement.dataset.theme = 'dark'
    else delete document.documentElement.dataset.theme
    try { localStorage.setItem('ieys.theme', next ? 'dark' : 'light') } catch { /* private window: fine */ }
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', next ? '#161513' : '#fbf8f1')
  }
  return (
    <button onClick={flip} aria-label={dark ? 'Switch to light mode' : 'Switch to dark mode'} title={dark ? 'Light mode' : 'Dark mode'}
      className={`ml-1 grid h-8 w-8 shrink-0 place-items-center rounded-full border border-line text-muted transition hover:border-olive hover:text-ink ${className}`}>
      <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
        {dark
          ? <><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></>
          : <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" />}
      </svg>
    </button>
  )
}

export function NavLink({ href, children, current = false, always = false }: { href: string; children: ReactNode; current?: boolean; always?: boolean }) {
  return (
    <a href={href} aria-current={current ? 'page' : undefined}
      className={`${always ? 'block' : 'hidden sm:block'} rounded-full px-3 py-1.5 text-[13.5px] transition ${current ? 'bg-lime-soft text-olive-deep' : 'text-muted hover:text-ink'}`}>{children}</a>
  )
}

/** A soft cumulus: overlapping puffs lit warm from above, cool underneath. */
export function Cloud({ className = '', flip = false }: { className?: string; flip?: boolean }) {
  const id = flip ? 'cl-b' : 'cl-a'
  return (
    <div aria-hidden data-cloud={flip ? 'right' : 'left'} className={`pointer-events-none will-change-transform ${className}`}>
    <svg viewBox="0 0 420 170" className="drift block h-auto w-full">
      <defs>
        <linearGradient id={id} gradientUnits="userSpaceOnUse" x1="0" y1="10" x2="0" y2="150">
          <stop offset="0" stopColor="var(--cloud-top)" />
          <stop offset=".55" stopColor="var(--cloud-top)" stopOpacity=".95" />
          <stop offset="1" stopColor="var(--cloud-bottom)" />
        </linearGradient>
        <filter id={`${id}-soft`} x="-10%" y="-10%" width="120%" height="130%"><feGaussianBlur stdDeviation="1.6" /></filter>
      </defs>
      <g fill={`url(#${id})`} filter={`url(#${id}-soft)`} transform={flip ? 'translate(420 0) scale(-1 1)' : undefined}>
        <circle cx="120" cy="92" r="46" />
        <circle cx="175" cy="70" r="58" />
        <circle cx="240" cy="82" r="50" />
        <circle cx="290" cy="104" r="36" />
        <circle cx="78" cy="116" r="30" />
        <circle cx="210" cy="44" r="34" />
        <ellipse cx="200" cy="132" rx="190" ry="20" />
        <ellipse cx="340" cy="138" rx="78" ry="6" />
      </g>
    </svg>
    </div>
  )
}

/** Frosted squares floating over the valley, like the ones in a window pane. */
function Tiles() {
  const tiles = [
    { l: '4%', b: '46%', s: 46, d: '0s' }, { l: '9%', b: '34%', s: 40, d: '-2s' }, { l: '2%', b: '22%', s: 38, d: '-4s' },
    { l: '13%', b: '52%', s: 34, d: '-1s' }, { l: '86%', b: '50%', s: 44, d: '-3s' }, { l: '90%', b: '36%', s: 40, d: '-5s' },
    { l: '82%', b: '28%', s: 36, d: '-2.5s' }, { l: '54%', b: '14%', s: 28, d: '-1.5s' },
  ]
  return (
    <div aria-hidden className="absolute inset-0 hidden sm:block">
      {tiles.map((t, i) => (
        <span key={i} data-rise={(0.12 + (i % 3) * 0.08).toFixed(2)} className="absolute" style={{ left: t.l, bottom: t.b, width: t.s, height: t.s }}>
          <span className="glass bob block size-full rounded-[12px]" style={{ animationDelay: t.d }} />
        </span>
      ))}
    </div>
  )
}
