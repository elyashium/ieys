import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Eyes, Wordmark } from '../brand'

/**
 * The first screen for someone with no profile yet. The landscape, clouds and glass tiles are drawn here in SVG
 * and CSS (no images), and every colour comes from tokens so dark mode turns it into dusk.
 * Numbers are real counts from the committed data: data/seed.db, data/email_study.json, data/hn_leads.json.
 */

const STATS = [
  { n: '55', label: 'startups', note: '41 researched by hand, 14 hiring right now' },
  { n: '64', label: 'founders', note: 'each with a public bio or source page' },
  { n: '1,376', label: 'job posts read', note: "from Hacker News' monthly hiring threads" },
  { n: '124', label: 'addresses checked', note: 'over SMTP, without sending a single email' },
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

export default function Landing({ start, online, hasProfile, onSettings }: { start: ReactNode; online: boolean; hasProfile: boolean; onSettings: () => void }) {
  const toStart = () => document.getElementById('start')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  const root = useRef<HTMLDivElement>(null)
  useScrollFx(root)
  return (
    <div ref={root} className="overflow-x-clip bg-hero font-display text-ink">
      {/* hero */}
      <section className="relative flex min-h-[min(100svh,980px)] flex-col items-center overflow-hidden bg-[linear-gradient(var(--hero)_35%,var(--sky))]">
        <Cloud className="absolute -left-16 top-2 w-[300px] md:-left-10 md:w-[420px]" />
        <Cloud flip className="absolute -right-20 top-16 w-[280px] md:-right-12 md:top-6 md:w-[400px]" />

        <PillNav className="rise relative z-10 mt-5">
          <NavLink href="#chat">Chat</NavLink>
          <NavLink href="#tracker">Tracker</NavLink>
          {hasProfile
            ? <a href="#founders" className={OLIVE_SM}>Your founders</a>
            : <button onClick={toStart} className={OLIVE_SM}>Start with your CV</button>}
        </PillNav>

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
          <Landscape />
          <Tiles />
          <div aria-hidden className="h-20 bg-[linear-gradient(var(--meadow-dark),var(--hero))] md:h-28" />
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
        <div className="relative z-10 mx-auto max-w-[640px] px-4">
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

// deterministic scatter so the meadow looks the same on every load
function rng(seed: number) { return () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646 }

function Pine({ x, y, h, fill }: { x: number; y: number; h: number; fill: string }) {
  const w = h * 0.34
  const tiers = [0, 0.28, 0.52].map((k) => {
    const top = y - h + k * h
    const bw = w * (0.55 + k * 0.9)
    return `M${x} ${top} L${x - bw / 2} ${top + h * 0.42} L${x + bw / 2} ${top + h * 0.42} Z`
  })
  return <path d={tiers.join(' ') + ` M${x - 2} ${y - h * 0.1} h4 v${h * 0.12} h-4 Z`} fill={fill} />
}

/**
 * Mountains over a lake with pines and a meadow in front. Drawn on a wide 2400 x 700 canvas (the scene spans
 * x = -400..2000 inside a shifted group) so wide screens show more valley instead of cropping the peaks.
 */
export function Landscape() {
  const r = rng(7)
  const pines: { x: number; y: number; h: number; f: string }[] = []
  for (let i = 0; i < 30; i++) pines.push({ x: -400 + r() * 700, y: 560 + r() * 45, h: 70 + r() * 110, f: r() > 0.5 ? 'var(--pine)' : 'var(--pine-2)' })
  for (let i = 0; i < 28; i++) pines.push({ x: 1320 + r() * 680, y: 555 + r() * 45, h: 60 + r() * 115, f: r() > 0.5 ? 'var(--pine)' : 'var(--pine-2)' })
  for (let i = 0; i < 46; i++) pines.push({ x: 260 + r() * 1100, y: 487 + r() * 6, h: 9 + r() * 17, f: 'var(--shore)' })
  for (let i = 0; i < 40; i++) pines.push({ x: -380 + r() * 2360, y: 452 + r() * 20, h: 8 + r() * 12, f: 'var(--mid-deep)' })
  pines.sort((a, b) => a.y - b.y)
  const flowers = Array.from({ length: 190 }, () => ({ x: -400 + r() * 2400, y: 598 + r() * 100, rr: 1.8 + r() * 2.6, c: ['var(--snow)', 'var(--far)', 'var(--cloud-top)', 'var(--lime)', 'var(--snow)'][Math.floor(r() * 5)] }))
  const tufts = Array.from({ length: 150 }, () => ({ x: -400 + r() * 2400, y: 600 + r() * 95, h: 7 + r() * 9 }))
  const birds = [[560, 190, 1], [600, 210, .8], [640, 182, .9], [1500, 150, .7], [1530, 168, .6]]
  const far = 'M-400 380 L-260 330 L-140 362 L0 400 L110 350 L190 372 L300 300 L390 342 L470 318 L560 362 L680 330 L760 372 L860 352 L960 380 L1060 320 L1150 268 L1235 170 L1300 228 L1360 262 L1440 236 L1520 290 L1600 270 L1720 220 L1820 268 L1900 250 L2000 300 V700 H-400 Z'
  return (
    <svg viewBox="0 0 2400 700" preserveAspectRatio="xMidYMax slice" aria-hidden className="relative z-[1] -mb-px block h-[300px] w-full bg-[linear-gradient(transparent_calc(100%-6px),var(--meadow-dark)_0)] sm:h-[380px] lg:h-[max(470px,26vw)]">
      <defs>
        <linearGradient id="ls-far" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="var(--far)" /><stop offset=".7" stopColor="var(--far)" stopOpacity=".75" /><stop offset="1" stopColor="var(--mid)" />
        </linearGradient>
        <linearGradient id="ls-mid" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="var(--mid)" /><stop offset="1" stopColor="var(--mid-deep)" />
        </linearGradient>
        <linearGradient id="ls-lake" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="var(--lake-top)" /><stop offset=".6" stopColor="var(--lake)" />
        </linearGradient>
        <linearGradient id="ls-meadow" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="var(--meadow)" /><stop offset="1" stopColor="var(--meadow-deep)" />
        </linearGradient>
        <linearGradient id="ls-lit" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="var(--far-lit)" /><stop offset="1" stopColor="var(--far-lit)" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="ls-mist" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="var(--sky)" stopOpacity="0" /><stop offset=".55" stopColor="var(--sky)" stopOpacity=".7" /><stop offset="1" stopColor="var(--sky)" stopOpacity="0" />
        </linearGradient>
        <radialGradient id="ls-sun">
          <stop offset="0" stopColor="var(--cloud-top)" stopOpacity=".95" /><stop offset=".35" stopColor="var(--cloud-top)" stopOpacity=".45" /><stop offset="1" stopColor="var(--cloud-top)" stopOpacity="0" />
        </radialGradient>
        <clipPath id="ls-lake-clip"><path d="M150 492 Q520 478 800 484 T1460 490 Q1520 524 1450 558 Q800 590 120 562 Q80 524 150 492 Z" /></clipPath>
      </defs>
      <g transform="translate(400 0)">
        {/* sky: warm glow behind the big peak, a few birds */}
        <circle cx="1235" cy="300" r="200" fill="url(#ls-sun)" />
        <g fill="none" stroke="var(--pine)" strokeWidth="2.2" strokeLinecap="round" opacity=".55">
          {birds.map(([x, y, k], i) => <path key={i} d={`M${x} ${y} q${7 * k} ${-7 * k} ${14 * k} 0 q${7 * k} ${-7 * k} ${14 * k} 0`} />)}
        </g>
        {/* hazy range behind everything */}
        <path d="M-400 330 L-250 290 L-90 320 L80 270 L220 300 L420 240 L560 285 L760 250 L900 290 L1020 240 L1110 210 L1180 250 L1420 200 L1560 240 L1700 190 L1850 240 L2000 220 V700 H-400 Z" fill="var(--far)" opacity=".38" />
        {/* far range, lit from the left, shadowed on the right */}
        <path d={far} fill="url(#ls-far)" />
        <g fill="var(--mid)" opacity=".32">
          <path d="M1235 170 L1300 228 L1360 262 L1310 330 L1245 300 Z" /><path d="M300 300 L390 342 L350 382 L312 360 Z" />
          <path d="M1720 220 L1820 268 L1760 320 Z" /><path d="M-260 330 L-140 362 L-210 390 Z" /><path d="M680 330 L760 372 L705 392 Z" />
        </g>
        <path d="M1235 170 L1150 268 L1060 320 L1180 312 L1228 262 Z" fill="url(#ls-lit)" />
        <path d="M300 300 L190 372 L270 366 L296 330 Z" fill="url(#ls-lit)" opacity=".8" />
        <path d="M1720 220 L1640 280 L1700 290 Z" fill="url(#ls-lit)" opacity=".7" />
        <path d="M1235 170 L1262 196 L1250 204 L1236 194 L1222 210 L1210 198 Z" fill="var(--snow)" />
        <path d="M300 300 L318 310 L306 316 L296 309 Z" fill="var(--snow)" />
        <path d="M1720 220 L1738 230 L1726 236 L1716 229 Z" fill="var(--snow)" />
        <g fill="none" stroke="var(--snow)" strokeLinecap="round" strokeWidth="2" opacity=".55">
          <path d="M1230 212 l-18 46" /><path d="M1244 208 l10 38" /><path d="M1222 226 l-26 54" /><path d="M1256 214 l22 40" />
          <path d="M304 318 l-10 22" /><path d="M1722 238 l-8 22" />
        </g>
        <rect x="-400" y="360" width="2400" height="120" fill="url(#ls-mist)" />
        {/* nearer hills with a darker foothill layer */}
        <path d="M-400 440 L-250 410 L-120 432 L0 450 L140 404 L240 428 L360 392 L470 438 L600 452 L700 470 L1000 474 L1100 440 L1220 400 L1330 420 L1460 380 L1600 410 L1760 392 L1880 420 L2000 404 V700 H-400 Z" fill="url(#ls-mid)" opacity=".9" />
        <path d="M-400 470 Q-200 446 0 466 T420 474 Q700 486 1000 480 T1500 470 Q1800 452 2000 466 V700 H-400 Z" fill="var(--mid-deep)" opacity=".55" />
        {/* lake: mirrored range, light, glint under the sun */}
        <path d="M150 492 Q520 478 800 484 T1460 490 Q1520 524 1450 558 Q800 590 120 562 Q80 524 150 492 Z" fill="url(#ls-lake)" />
        <g clipPath="url(#ls-lake-clip)">
          <path d={far} fill="var(--far)" opacity=".22" transform="translate(0 980) scale(1 -1)" />
          <g stroke="var(--snow)" strokeLinecap="round" opacity=".7">
            {[500, 510, 520, 532, 544].map((y, i) => <path key={i} d={`M${1235 - 40 + i * 6} ${y} h${80 - i * 12}`} strokeWidth="2.4" strokeDasharray="14 9" />)}
          </g>
          <g stroke="var(--snow)" strokeLinecap="round" opacity=".5">
            <path d="M560 512 h120" strokeWidth="2" /><path d="M760 524 h180" strokeWidth="2" /><path d="M640 540 h90" strokeWidth="1.5" />
            <path d="M1010 506 h110" strokeWidth="1.5" /><path d="M420 530 h60" strokeWidth="1.5" /><path d="M300 548 h80" strokeWidth="1.5" />
          </g>
        </g>
        <path d="M880 500 q40 -14 90 0 q-45 6 -90 0 Z" fill="var(--shore)" />
        <path d="M1380 496 q30 -10 70 -2 q-36 6 -70 2 Z" fill="var(--shore)" />
        {pines.map((p, i) => <Pine key={i} x={p.x} y={p.y} h={p.h} fill={p.f} />)}
        {/* meadow, rocks, grass and flowers */}
        <path d="M-400 586 Q-120 556 120 590 T520 590 T1040 584 Q1300 556 1600 580 T2000 576 V700 H-400 Z" fill="url(#ls-meadow)" />
        <g>
          <path d="M150 640 q30 -40 90 -34 q40 6 50 34 Z" fill="var(--rock)" /><path d="M176 616 q26 -12 54 -8" stroke="var(--snow)" strokeWidth="2.5" fill="none" strokeLinecap="round" opacity=".6" />
          <path d="M1180 628 q40 -34 96 -26 q30 8 34 26 Z" fill="var(--rock)" /><path d="M1210 608 q30 -10 58 -4" stroke="var(--snow)" strokeWidth="2.5" fill="none" strokeLinecap="round" opacity=".6" />
          <path d="M-260 650 q24 -30 70 -26 q30 6 36 26 Z" fill="var(--rock)" />
          <path d="M1780 640 q30 -36 84 -30 q28 6 32 30 Z" fill="var(--rock)" />
        </g>
        <path d="M-400 652 Q-100 616 300 646 Q640 668 1000 650 T1600 640 T2000 646 V740 H-400 Z" fill="var(--meadow-dark)" />
        <g stroke="var(--meadow-dark)" strokeWidth="2" strokeLinecap="round" fill="none" opacity=".8">
          {tufts.map((t, i) => <path key={i} d={`M${t.x} ${t.y} l-3 ${-t.h} M${t.x + 3} ${t.y} l1 ${-t.h - 3} M${t.x + 6} ${t.y} l5 ${-t.h + 1}`} />)}
        </g>
        {flowers.map((f, i) => (
          <g key={i}>
            <path d={`M${f.x} ${f.y + f.rr} v${f.rr * 2.4}`} stroke="var(--meadow-deep)" strokeWidth="1.2" />
            <circle cx={f.x} cy={f.y} r={f.rr} fill={f.c} />
            <circle cx={f.x} cy={f.y} r={f.rr * 0.38} fill="var(--marker)" opacity=".9" />
          </g>
        ))}
      </g>
    </svg>
  )
}
