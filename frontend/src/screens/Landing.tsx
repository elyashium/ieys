import { useEffect, useRef, type ReactNode } from 'react'
import { Wordmark } from '../brand'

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
    const clouds = [...el.querySelectorAll<HTMLElement>('[data-cloud]')]
    const tiles = [...el.querySelectorAll<HTMLElement>('[data-rise]')]
    const reveals = [...el.querySelectorAll<HTMLElement>('.reveal')]
    let raf = 0
    const tick = () => {
      raf = 0
      const vh = window.innerHeight
      for (const c of clouds) {
        const top = c.parentElement!.getBoundingClientRect().top
        const p = (vh - top) / vh                      // 0: section just below the fold, 1: section top at the top
        const dir = c.dataset.cloud === 'right' ? 1 : -1
        const enter = Math.max(0, Math.min(1, 1 - p))  // 1 = still off to the side
        const leave = Math.max(0, p - 1)               // grows as the section scrolls away
        const x = dir * (enter * 38 + leave * 22)
        const y = -Math.max(0, p) * 70
        c.style.transform = `translate3d(${x.toFixed(2)}vw, ${y.toFixed(1)}px, 0) scale(${(1 + leave * 0.12).toFixed(3)})`
        c.style.opacity = String(Math.max(0, Math.min(1, p * 1.6)))
      }
      for (const r of reveals) if (!r.classList.contains('in') && r.getBoundingClientRect().top < vh * 0.9) r.classList.add('in')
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
          <NavLink href="#data">Data</NavLink>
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
            <a href="#how" className="rounded-full border border-line bg-surface/70 px-6 py-3 text-[15px] text-ink backdrop-blur transition hover:border-ink">How it works</a>
          </div>
        </div>

        <div className="pointer-events-none relative mt-auto w-full">
          <Landscape />
          <Tiles />
        </div>
      </section>

      {/* numbers */}
      <section className="relative mx-auto max-w-[1120px] px-4 pb-10 pt-16 md:pt-24">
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

      {/* steps */}
      <section id="how" className="relative scroll-mt-6 overflow-hidden px-4 pb-20 pt-20 md:pt-28">
        <Cloud className="absolute -left-24 top-10 w-[320px] opacity-90 md:w-[480px]" />
        <Cloud flip className="absolute -right-16 top-[46%] hidden w-[300px] md:block" />
        <div aria-hidden className="absolute inset-y-0 left-[3%] hidden border-l border-line md:block" />
        <div aria-hidden className="absolute inset-y-0 right-[3%] hidden border-l border-line md:block" />
        <div className="relative mx-auto max-w-[1120px]">
          <div className="reveal text-center">
            <span className="inline-block rounded-full bg-lime-soft px-3.5 py-1.5 text-[13.5px] font-medium text-olive-deep">You stay in the loop</span>
            <h2 className="mx-auto mt-5 max-w-[620px] text-[34px] font-medium leading-[1.08] tracking-[-0.025em] md:text-[52px]">
              ieys drafts. You decide what goes out.
            </h2>
          </div>
          <ol className="mt-14 grid gap-12 md:mt-20 md:grid-cols-3 md:gap-8">
            {STEPS.map((s, i) => (
              <li key={s.n} style={{ transitionDelay: `${i * 140}ms` }} className="reveal flex items-end gap-4 md:block">
                <span aria-hidden className={`block shrink-0 text-[120px] font-semibold leading-[.8] tracking-[-0.06em] md:text-[220px] ${s.tone}`}>{s.n}</span>
                <div className="md:mt-6">
                  <h3 className="text-[22px] font-medium tracking-[-0.015em] md:text-[26px]"><span className="sr-only">Step {s.n}: </span>{s.title}</h3>
                  <p className="mt-2 max-w-[340px] text-[15px] leading-relaxed text-muted">{s.body}</p>
                </div>
              </li>
            ))}
          </ol>
          <ul className="mt-16 flex flex-wrap justify-center gap-2.5 text-[13.5px]">
            {[online ? 'Online, it never sends email. You send from your own inbox.' : 'It sends only to your own test address.', 'It never opens LinkedIn.', "It never invents a fact about you or them."].map((t) => (
              <li key={t} className="rounded-full border border-line bg-surface px-3.5 py-1.5 text-muted">{t}</li>
            ))}
          </ul>
        </div>
      </section>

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

      <footer className="border-t border-line bg-hero px-4 py-8">
        <div className="mx-auto flex max-w-[1120px] flex-wrap items-center justify-between gap-4 text-[13.5px] text-muted">
          <Wordmark size={18} />
          <nav className="flex flex-wrap gap-x-5 gap-y-2">
            <a href="#chat" className="hover:text-ink">Chat</a>
            <a href="#founders" className="hover:text-ink">Your founders</a>
            <a href="#people" className="hover:text-ink">Workbench</a>
            <a href="#data" className="hover:text-ink">Data and email study</a>
            <button onClick={onSettings} className="hover:text-ink">Settings</button>
            <a href="https://github.com/elyashium/ieys" target="_blank" rel="noreferrer" className="hover:text-ink">Source</a>
          </nav>
        </div>
      </footer>
    </div>
  )
}

export const OLIVE_SM = 'rounded-full bg-olive px-4 py-2 text-[13.5px] font-medium text-hero transition hover:bg-olive-deep'

/** The floating pill nav: wordmark on the left, links and one olive action on the right. */
export function PillNav({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <nav className={`flex items-center gap-0.5 rounded-full border border-line bg-surface/85 py-1.5 pl-4 pr-1.5 font-display shadow-[0_6px_24px_-14px_rgba(0,0,0,.35)] backdrop-blur ${className}`}>
      <a href="#home" aria-label="ieys home" className="mr-2"><Wordmark size={20} /></a>
      {children}
    </nav>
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

/** Mountains over a lake with pines and a meadow in front. Drawn wide and cropped from the centre. */
export function Landscape() {
  const r = rng(7)
  const pines: { x: number; y: number; h: number; f: string }[] = []
  for (let i = 0; i < 16; i++) pines.push({ x: 10 + r() * 280, y: 560 + r() * 40, h: 70 + r() * 90, f: r() > 0.5 ? 'var(--pine)' : 'var(--pine-2)' })
  for (let i = 0; i < 14; i++) pines.push({ x: 1330 + r() * 270, y: 555 + r() * 40, h: 60 + r() * 95, f: r() > 0.5 ? 'var(--pine)' : 'var(--pine-2)' })
  for (let i = 0; i < 26; i++) pines.push({ x: 300 + r() * 1020, y: 487 + r() * 6, h: 10 + r() * 16, f: 'var(--shore)' })
  pines.sort((a, b) => a.y - b.y)
  const flowers = Array.from({ length: 120 }, () => ({ x: r() * 1600, y: 600 + r() * 95, rr: 1.6 + r() * 2.4, c: ['var(--snow)', 'var(--far)', 'var(--cloud-top)', 'var(--lime)'][Math.floor(r() * 4)] }))
  return (
    <svg viewBox="0 0 1600 700" preserveAspectRatio="xMidYMax slice" aria-hidden className="block h-[300px] w-full sm:h-[380px] lg:h-[470px]">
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
      </defs>
      {/* far range with a lit snowy peak on the right */}
      <path d="M0 400 L110 350 L190 372 L300 300 L390 342 L470 318 L560 362 L680 330 L760 372 L860 352 L960 380 L1060 320 L1150 268 L1235 170 L1300 228 L1360 262 L1440 236 L1520 290 L1600 270 V700 H0 Z" fill="url(#ls-far)" />
      <path d="M1235 170 L1150 268 L1060 320 L1180 312 L1228 262 Z" fill="url(#ls-lit)" />
      <path d="M300 300 L190 372 L270 366 L296 330 Z" fill="url(#ls-lit)" opacity=".8" />
      <path d="M1235 170 L1262 196 L1250 204 L1236 194 L1222 210 L1210 198 Z" fill="var(--snow)" />
      <path d="M300 300 L318 310 L306 316 L296 309 Z" fill="var(--snow)" />
      {/* nearer hills */}
      <path d="M0 450 L140 404 L240 428 L360 392 L470 438 L600 452 L700 470 L1000 474 L1100 440 L1220 400 L1330 420 L1460 380 L1600 410 V700 H0 Z" fill="url(#ls-mid)" opacity=".9" />
      {/* lake */}
      <path d="M210 492 Q520 478 800 484 T1410 490 Q1470 524 1400 558 Q800 590 170 562 Q130 524 210 492 Z" fill="url(#ls-lake)" />
      <g stroke="var(--snow)" strokeLinecap="round" opacity=".55">
        <path d="M560 512 h120" strokeWidth="2" /><path d="M760 524 h180" strokeWidth="2" /><path d="M640 540 h90" strokeWidth="1.5" />
        <path d="M1010 506 h110" strokeWidth="1.5" /><path d="M420 530 h60" strokeWidth="1.5" /><path d="M1120 536 h70" strokeWidth="1.5" />
      </g>
      {/* little island */}
      <path d="M880 500 q40 -14 90 0 q-45 6 -90 0 Z" fill="var(--shore)" />
      {pines.map((p, i) => <Pine key={i} x={p.x} y={p.y} h={p.h} fill={p.f} />)}
      {/* meadow and rocks */}
      <path d="M0 590 Q260 548 520 590 T1040 584 Q1300 556 1600 580 V700 H0 Z" fill="url(#ls-meadow)" />
      <path d="M150 640 q30 -40 90 -34 q40 6 50 34 Z" fill="var(--rock)" />
      <path d="M1180 628 q40 -34 96 -26 q30 8 34 26 Z" fill="var(--rock)" />
      <path d="M0 650 Q300 610 640 660 T1600 640 V700 H0 Z" fill="var(--meadow-dark)" opacity=".85" />
      <g>
        {flowers.map((f, i) => <circle key={i} cx={f.x} cy={f.y} r={f.rr} fill={f.c} />)}
      </g>
    </svg>
  )
}
