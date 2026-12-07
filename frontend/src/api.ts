// The confirmed profile is also kept in this browser. Online, a server instance can be replaced between two
// clicks (serverless), so when the server says "no profile" we quietly confirm it again and retry once.
const PROFILE_KEY = 'ieys.profile.v1'
function storedProfile(): unknown | null {
  try { const s = localStorage.getItem(PROFILE_KEY); return s ? JSON.parse(s) : null } catch { return null }
}
/** A short fingerprint of the confirmed profile, so things cached for one CV are not reused for another. */
export function profileSig(): string {
  let s = ''
  try { s = localStorage.getItem(PROFILE_KEY) ?? '' } catch { /* private window */ }
  let h = 0
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0
  return `${s.length}.${h >>> 0}`
}

export async function restoreProfile(): Promise<boolean> {
  const p = storedProfile()
  if (!p) return false
  const res = await fetch('/api/profile/confirm', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(p) })
  return res.ok
}

// Online, the browser holds the durable copy of your workspace (see backend/app/sync.py): every write returns it, and a
// server instance that is behind asks for it back. Locally the server never sends one, so this stays empty.
const SYNC_KEY = 'ieys.sync.v1'
let syncRev = 0
try { syncRev = Number(JSON.parse(localStorage.getItem(SYNC_KEY) ?? 'null')?.rev ?? 0) || 0 } catch { /* private window */ }
function keepSync(snap: { rev: number }) {
  syncRev = snap.rev
  try { localStorage.setItem(SYNC_KEY, JSON.stringify(snap)) } catch { /* full or private: the server copy still works */ }
}
async function pushSync(): Promise<boolean> {
  let snap: string | null = null
  try { snap = localStorage.getItem(SYNC_KEY) } catch { /* private window */ }
  if (!snap) return false
  const res = await fetch('/api/sync/import', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: snap })
  return res.ok
}

// Thin fetch wrapper. Errors come back as Error with the server's "detail" message.
export async function api<T = any>(path: string, init?: RequestInit & { json?: unknown }, retried = false): Promise<T> {
  const headers: Record<string, string> = {}
  let body = init?.body
  if (init?.json !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(init.json)
  }
  if (syncRev) headers['x-ieys-rev'] = String(syncRev)
  const res = await fetch(`/api${path}`, { ...init, headers: { ...headers, ...(init?.headers as any) }, body })
  if (res.ok && path === '/profile/confirm' && init?.json !== undefined) {
    try { localStorage.setItem(PROFILE_KEY, JSON.stringify(init.json)) } catch { /* private window: fine */ }
  }
  if (!res.ok) {
    let detail: any = res.statusText
    try {
      const j = await res.json()
      detail = j.detail ?? j
    } catch { /* not json */ }
    if (res.status === 409 && !retried && isBehind(detail) && await pushSync()) {
      return api<T>(path, init, true)              // this server instance was behind; it has your copy now
    }
    if (res.status === 409 && !retried && String(detail).includes('confirm your background') && await restoreProfile()) {
      return api<T>(path, init, true)
    }
    const err = new Error(typeof detail === 'string' ? detail : detail?.message ?? 'request failed') as Error & { data?: any; status?: number }
    err.data = detail
    err.status = res.status
    throw err
  }
  const ct = res.headers.get('content-type') ?? ''
  if (!ct.includes('json')) return res.text() as Promise<T>
  const data = await res.json()
  if (data && typeof data === 'object' && data._sync) {
    keepSync(data._sync)
    delete data._sync
  }
  return data as T
}

/** The 409 the sync middleware sends: {"detail": "...older copy...", "sync": true}. */
function isBehind(detail: unknown): boolean {
  return typeof detail === 'string' && detail.includes('older copy of your workspace')
}

export type Evidence = { side: 'me' | 'them'; fact_id: number; text: string; url?: string; excerpt?: string; source?: string }
export type Component = { key: string; points: number; max: number; reason: string; evidence: Evidence[] }
export type Ranked = {
  person_id: number; rank: number; score: number; name: string; role: string; is_founder?: boolean; company: string; startup_id: number
  city: string | null; one_liner: string; themes: string[]; team_size: number | null; components: Component[]
  reasons: Component[]; unknowns: string[]; plan: { depth: string; why: string }; draft_id?: number
  contact: { label: string; status: string | null; method: string | null; address?: string; reason?: string; provider?: string }
}
export type Claim = { id: string; side: 'me' | 'them'; kind: string; text: string; phrasing: string; url?: string; excerpt?: string; source?: string; note?: string }
export type Report = {
  ok: boolean; words: number; questions: number
  errors: { code: string; message: string }[]; warnings: { code: string; message: string; sentence?: string }[]
  sentences: { text: string; supported: boolean; kind?: string; side?: string; claim_id?: string }[]
  link?: { level: 'strong' | 'thin'; why: string; shared?: string[] }
}

export const THEMES = ['agents', 'voice', 'evals', 'rag', 'knowledge-graph', 'vision', 'robotics', 'drones', 'devtools',
  'infra', 'observability', 'automation', 'video', 'enterprise', 'research']

export const CONTACT_LABEL: Record<string, string> = {
  verified: 'Verified', published_named: 'Published', published_for_applicants: 'Asked to be emailed', catch_all: 'Catch-all, unproven', pattern_supported: 'Company pattern',
  pattern_guess: 'Guess', unknown: 'Unchecked', invalid: 'Rejected', none: 'No route',
}
export const STATUS_LABEL: Record<string, string> = {
  drafted: 'Drafted', previewed: 'Preview (.eml)', test_sent: 'Self-test sent', marked_sent: 'Sent by me', sent: 'Sent by ieys',
  follow_up_due: 'Follow-up due', replied: 'Replied', bounced: 'Bounced', closed: 'Closed',
}

/** "104 founders and 13 hiring contacts": the same words the landing page and the docs use. */
export function headcount(people: { is_founder?: boolean }[]): string {
  const f = people.filter((p) => p.is_founder !== false).length
  const h = people.length - f
  return `${f} founder${f === 1 ? '' : 's'}${h ? ` and ${h} hiring contact${h === 1 ? '' : 's'}` : ''}`
}
