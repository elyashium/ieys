// Thin fetch wrapper. Errors come back as Error with the server's "detail" message.
export async function api<T = any>(path: string, init?: RequestInit & { json?: unknown }): Promise<T> {
  const headers: Record<string, string> = {}
  let body = init?.body
  if (init?.json !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(init.json)
  }
  const res = await fetch(`/api${path}`, { ...init, headers: { ...headers, ...(init?.headers as any) }, body })
  if (!res.ok) {
    let detail: any = res.statusText
    try {
      const j = await res.json()
      detail = j.detail ?? j
    } catch { /* not json */ }
    const err = new Error(typeof detail === 'string' ? detail : detail?.message ?? 'request failed') as Error & { data?: any; status?: number }
    err.data = detail
    err.status = res.status
    throw err
  }
  const ct = res.headers.get('content-type') ?? ''
  return (ct.includes('json') ? res.json() : res.text()) as Promise<T>
}

export type Evidence = { side: 'me' | 'them'; fact_id: number; text: string; url?: string; excerpt?: string; source?: string }
export type Component = { key: string; points: number; max: number; reason: string; evidence: Evidence[] }
export type Ranked = {
  person_id: number; rank: number; score: number; name: string; role: string; company: string; startup_id: number
  city: string | null; one_liner: string; themes: string[]; team_size: number | null; components: Component[]
  reasons: Component[]; unknowns: string[]; plan: { depth: string; why: string }; draft_id?: number
  contact: { label: string; status: string | null; method: string | null; address?: string; reason?: string; provider?: string }
}
export type Claim = { id: string; side: 'me' | 'them'; kind: string; text: string; phrasing: string; url?: string; excerpt?: string; source?: string; note?: string }
export type Report = {
  ok: boolean; words: number; questions: number
  errors: { code: string; message: string }[]; warnings: { code: string; message: string; sentence?: string }[]
  sentences: { text: string; supported: boolean; kind?: string; side?: string; claim_id?: string }[]
}

export const THEMES = ['agents', 'voice', 'evals', 'rag', 'knowledge-graph', 'vision', 'robotics', 'drones', 'devtools',
  'infra', 'observability', 'automation', 'video', 'enterprise', 'research']

export const CONTACT_LABEL: Record<string, string> = {
  verified: 'Verified', published_named: 'Published', catch_all: 'Catch-all', pattern_supported: 'Pattern',
  pattern_guess: 'Guess', unknown: 'Unchecked', invalid: 'Rejected', none: 'No route',
}
export const STATUS_LABEL: Record<string, string> = {
  drafted: 'Drafted', previewed: 'Preview (.eml)', test_sent: 'Self-test sent', marked_sent: 'Sent by me',
  follow_up_due: 'Follow-up due', replied: 'Replied', bounced: 'Bounced', closed: 'Closed',
}
