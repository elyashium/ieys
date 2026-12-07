import { useEffect, useState } from 'react'
import { api, restoreProfile } from './api'
import { Badge, cx } from './ui'
import Background from './screens/Background'
import People from './screens/People'
import Emails from './screens/Emails'
import Tracker from './screens/Tracker'
import Inspector from './screens/Inspector'
import Data from './screens/Data'
import Chat from './screens/Chat'
import Home from './screens/Home'
import Write from './screens/Write'
import Settings from './screens/Settings'
import Campaigns from './screens/Campaigns'
import { Wordmark } from './brand'
import { NavLink, PillNav, ThemeToggle } from './screens/Landing'

type Health = { llm: boolean; model: string; send_mode: string; test_recipient_set: boolean; profile_version: number | null; public?: boolean; provider?: string }

const STEPS = [
  { id: 'background', n: 1, label: 'Background', hint: 'What we read from you' },
  { id: 'people', n: 2, label: 'People', hint: 'Ranked founders' },
  { id: 'emails', n: 3, label: 'Emails', hint: 'Review and test' },
  { id: 'tracker', n: 4, label: 'Tracker', hint: 'What happened next' },
]
const CHAT = { id: 'chat', label: 'Chat with ieys', hint: 'Same flow, by text or WhatsApp' }
const TOOLS = [
  { id: 'data', label: 'Data and emails study' },
  { id: 'inspector', label: 'Inspector' },
]

/** Hash routes: #people, #emails/12, #inspector/draft/12 ... so the back button and links work. */
function useRoute(): [string[], (r: string) => void] {
  const read = () => (location.hash.replace(/^#\/?/, '') || 'home').split('/')
  const [route, setRoute] = useState(read)
  useEffect(() => {
    const on = () => setRoute(read())
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  return [route, (r: string) => { location.hash = r }]
}

export default function App() {
  const [route, go] = useRoute()
  const [health, setHealth] = useState<Health | null>(null)
  const [navOpen, setNavOpen] = useState(false)
  const refreshHealth = () => api<Health>('/health')
    .then(async (h) => (h.public && !h.profile_version && await restoreProfile()) ? api<Health>('/health') : h)   // new server instance
    .then(setHealth).catch(() => setHealth(null))
  useEffect(() => { refreshHealth() }, [route[0]])
  const page = route[0]
  const hasProfile = !!health?.profile_version
  const [showSettings, setShowSettings] = useState(() => route[1] === 'settings')   // #home/settings opens it
  const [landing, setLanding] = useState(false)   // the landing page brings its own nav

  // Online, visitors get their founders, the founder page, the tracker and chat. The database, run logs and
  // the rest of the workbench are the operator's (the server refuses them too).
  const CLIENT = ['home', 'founders', 'write', 'chat', 'tracker', 'campaigns']
  const pub = !!health?.public
  useEffect(() => { if (pub && !CLIENT.includes(page)) go('home') }, [pub, page])
  if (pub && !CLIENT.includes(page)) return null

  if (CLIENT.includes(page) && (pub || page !== 'tracker')) {
    return (
      <div className={cx(page === 'chat' ? 'md:h-[100dvh] md:overflow-hidden' : page === 'write' ? 'min-h-screen lg:h-[100dvh] lg:overflow-hidden' : 'min-h-screen', !landing && 'bg-[linear-gradient(var(--sky),var(--hero)_480px)]')}>
        {!landing && (
          <div className="sticky top-0 z-30 flex flex-col items-center gap-2 px-3 pt-3">
            <PillNav>
              <NavLink href="#founders" current={page === 'founders'} always>Founders</NavLink>
              <NavLink href="#campaigns" current={page === 'campaigns'}>Campaigns</NavLink>
              <NavLink href="#chat" current={page === 'chat'}>Chat</NavLink>
              <NavLink href="#tracker" current={page === 'tracker'}>Tracker</NavLink>
              {!pub && <NavLink href="#people">Workbench</NavLink>}
              <button onClick={() => setShowSettings(true)} className="ml-1 rounded-full border border-line px-3.5 py-1.5 text-[13.5px] text-muted transition hover:border-olive hover:text-ink">Settings</button>
            </PillNav>
            {/* phones: the pill only fits the logo, Founders and Settings, so the other pages get their own row */}
            <nav aria-label="Pages" className="flex gap-0.5 rounded-full border border-line bg-surface/85 p-1 font-display shadow-[0_6px_24px_-14px_rgba(0,0,0,.35)] backdrop-blur sm:hidden">
              {([['campaigns', 'Campaigns'], ['chat', 'Chat'], ['tracker', 'Tracker']] as const).map(([k, l]) => (
                <a key={k} href={`#${k}`} aria-current={page === k ? 'page' : undefined}
                  className={cx('rounded-full px-3.5 py-1 text-[13px] transition', page === k ? 'bg-lime-soft text-olive-deep' : 'text-muted')}>{l}</a>
              ))}
            </nav>
          </div>
        )}
        {health?.public && !landing && page !== 'chat' && page !== 'write' && (
          <p className="mx-auto mt-3 max-w-[760px] px-4 text-center font-display text-[12.5px] text-faint">
            Online version: your CV stays in a private workspace for this browser and is deleted after 2 days idle.
            {health.provider === 'groq' ? ' Research and drafts are written with Groq.' : ''} ieys never sends email; you send from your own inbox.
          </p>
        )}
        {(page === 'home' || page === 'founders') && <Home view={page} go={go} hasProfile={hasProfile} onProfile={refreshHealth} onLanding={setLanding} onSettings={() => setShowSettings(true)} />}
        {page === 'write' && <Write pid={Number(route[1])} go={go} />}
        {page === 'chat' && <Chat onProfile={refreshHealth} />}
        {page === 'campaigns' && <Campaigns id={route[1] ? Number(route[1]) : undefined} go={go} />}
        {page === 'tracker' && <main className="mx-auto max-w-6xl px-4 pb-16 pt-6 md:px-8"><Tracker go={go} /></main>}
        {showSettings && <Settings onClose={() => { setShowSettings(false); refreshHealth() }} />}
      </div>
    )
  }

  const navItem = (id: string, label: string, n?: number, hint?: string) => {
    const active = page === id
    const locked = !hasProfile && !['background', 'data', 'inspector', 'chat'].includes(id)
    return (
      <button key={id} onClick={() => { go(id); setNavOpen(false) }} aria-current={active ? 'page' : undefined}
        className={cx('group flex w-full items-center gap-3 rounded-md px-2.5 py-2 text-left transition', active ? 'bg-accent-soft text-accent' : 'text-ink hover:bg-sunken', locked && 'opacity-55')}>
        {n !== undefined && (
          <span className={cx('flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-[12px] font-semibold', active ? 'border-accent bg-accent text-accent-ink' : 'border-line bg-surface text-muted')}>{n}</span>
        )}
        <span className="min-w-0">
          <span className="block text-[13.5px] font-medium">{label}</span>
          {hint && <span className="block truncate text-[11.5px] text-faint">{hint}</span>}
        </span>
      </button>
    )
  }

  return (
    <div className="min-h-screen md:flex">
      <aside className={cx('border-line bg-surface md:sticky md:top-0 md:h-screen md:w-60 md:shrink-0 md:border-r', 'border-b md:border-b-0')}>
        <div className="flex items-center justify-between px-4 py-3.5 md:block">
          <div className="flex items-center justify-between gap-2">
            <a href="#home" className="flex items-center gap-2" aria-label="ieys home">
              <Wordmark size={26} />
            </a>
            <ThemeToggle className="ml-auto" />
          </div>
          <button className="rounded-md border border-line px-2 py-1 text-[12px] md:hidden" onClick={() => setNavOpen(!navOpen)} aria-expanded={navOpen}>Menu</button>
        </div>
        <nav className={cx('space-y-0.5 px-2 pb-3 md:block', navOpen ? 'block' : 'hidden')}>
          {STEPS.map((s) => navItem(s.id, s.label, s.n, s.hint))}
          <div className="px-2.5 pb-1 pt-4 text-[11px] font-semibold uppercase tracking-wide text-faint">Or just text it</div>
          {navItem(CHAT.id, CHAT.label, undefined, CHAT.hint)}
          <div className="px-2.5 pb-1 pt-4 text-[11px] font-semibold uppercase tracking-wide text-faint">Under the hood</div>
          {TOOLS.map((t) => navItem(t.id, t.label))}
        </nav>
        {health && (
          <div className={cx('space-y-1.5 border-t border-line px-4 py-3 text-[12px] text-muted md:absolute md:bottom-0 md:w-60', navOpen ? 'block' : 'hidden md:block')}>
            <div className="flex items-center justify-between"><span>Writer</span><Badge tone={health.llm ? 'good' : 'neutral'}>{health.llm ? health.model : 'template (no model)'}</Badge></div>
            <div className="flex items-center justify-between"><span>Send mode</span><Badge tone={health.send_mode === 'test' ? 'warn' : 'neutral'}>{health.send_mode === 'test' ? 'test to me' : 'dry (.eml)'}</Badge></div>
            <div className="flex items-center justify-between"><span>Profile</span><span>{health.profile_version ? `v${health.profile_version}` : 'not confirmed'}</span></div>
          </div>
        )}
      </aside>
      <main className="min-w-0 flex-1 px-4 py-5 md:px-8 md:py-7">
        {page === 'background' && <Background onConfirmed={() => { refreshHealth(); go('people') }} />}
        {page === 'people' && <People go={go} open={route[1] ? Number(route[1]) : undefined} />}
        {page === 'emails' && <Emails go={go} draftId={route[1] ? Number(route[1]) : undefined} health={health} />}
        {page === 'tracker' && <Tracker go={go} />}
        {page === 'inspector' && <Inspector draftId={route[1] === 'draft' ? Number(route[2]) : undefined} />}
        {page === 'data' && <Data />}
      </main>
    </div>
  )
}

export function PageHeader({ title, sub, action }: { title: string; sub?: React.ReactNode; action?: React.ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-[24px] font-semibold tracking-tight"><span className="hl">{title}</span></h1>
        {sub && <p className="mt-0.5 max-w-2xl text-muted">{sub}</p>}
      </div>
      {action}
    </div>
  )
}
