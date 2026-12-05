import { useEffect, useState } from 'react'
import { api, THEMES } from '../api'
import { PageHeader } from '../App'
import { Badge, Button, Card, cx, Spinner } from '../ui'

type Fact = { id: string; kind: string; value: any; inferred: boolean; origin: { type: string; page: number | null; section: string; excerpt: string } }
type Question = { id: string; text: string }
type Prefs = { themes: string[]; cities: string[]; remote_ok: boolean; max_team_size: number; pay_floor_month: number }

const STORE = 'cg.background.v1'
const DEFAULT_PREFS: Prefs = { themes: [], cities: [], remote_ok: true, max_team_size: 50, pay_floor_month: 25000 }

function load(): any {
  try { return JSON.parse(localStorage.getItem(STORE) || 'null') } catch { return null }
}
function save(v: any) {
  try { localStorage.setItem(STORE, JSON.stringify(v)) } catch { /* private mode: fine */ }
}
const uid = () => Math.random().toString(36).slice(2, 10)
const manual = (kind: string, value: any): Fact => ({ id: uid(), kind, value, inferred: false, origin: { type: 'manual', page: null, section: 'added by you', excerpt: '' } })

function Origin({ f }: { f: Fact }) {
  const where = f.origin.type === 'manual' ? 'added by you' : f.origin.type === 'model' ? 'read by the model' : `CV${f.origin.page ? ` p${f.origin.page}` : ''} · ${f.origin.section}`
  return <span className="text-[11px] text-faint" title={f.origin.excerpt ? `“${f.origin.excerpt}”` : undefined}>{where}{f.inferred && <> · <span className="text-warn">inferred, please check</span></>}</span>
}

const input = 'w-full rounded-md border border-line bg-surface px-2.5 py-1.5 text-[13px] placeholder:text-faint focus:border-accent focus:outline-none'

export default function Background({ onConfirmed }: { onConfirmed: () => void }) {
  const saved = load()
  const [facts, setFacts] = useState<Fact[] | null>(saved?.facts ?? null)
  const [answers, setAnswers] = useState<Record<string, string>>(saved?.answers ?? {})
  const [prefs, setPrefs] = useState<Prefs>(saved?.prefs ?? DEFAULT_PREFS)
  const [source, setSource] = useState<string>(saved?.source ?? '')
  const [questions, setQuestions] = useState<Question[]>([])
  const [paste, setPaste] = useState('')
  const [busy, setBusy] = useState<'' | 'parse' | 'confirm'>('')
  const [error, setError] = useState('')
  const [missing, setMissing] = useState<string[]>(saved?.missing ?? [])
  const [current, setCurrent] = useState<any>(null)

  useEffect(() => {
    api('/profile').then((r) => { setQuestions(r.questions); setCurrent(r.profile ? r : null) })
  }, [])
  useEffect(() => { if (facts) save({ facts, answers, prefs, source, missing }) }, [facts, answers, prefs, source, missing])

  async function parse(file?: File) {
    setBusy('parse'); setError('')
    const fd = new FormData()
    if (file) fd.append('file', file)
    else fd.append('text', paste)
    try {
      const r = await api('/profile/parse', { method: 'POST', body: fd })
      setFacts(r.facts); setMissing(r.missing); setSource(r.source ?? 'pasted text'); setQuestions(r.questions)
      const interests = r.facts.filter((f: Fact) => f.kind === 'interest').map((f: Fact) => String(f.value))
      const loc = r.facts.find((f: Fact) => f.kind === 'location')?.value
      setPrefs((p) => ({ ...p, themes: p.themes.length ? p.themes : interests.filter((t: string) => THEMES.includes(t)), cities: p.cities.length ? p.cities : [loc, 'Bengaluru'].filter(Boolean) }))
    } catch (e: any) { setError(e.message) } finally { setBusy('') }
  }

  async function confirm() {
    if (!facts) return
    setBusy('confirm'); setError('')
    try {
      await api('/profile/confirm', { method: 'POST', json: { facts, answers, prefs, source_name: source } })
      onConfirmed()
    } catch (e: any) { setError(e.message) } finally { setBusy('') }
  }

  const of = (k: string) => (facts ?? []).filter((f) => f.kind === k)
  const update = (id: string, value: any) => setFacts((fs) => fs!.map((f) => (f.id === id ? { ...f, value, inferred: false } : f)))
  const remove = (id: string) => setFacts((fs) => fs!.filter((f) => f.id !== id))
  const add = (f: Fact) => setFacts((fs) => [...(fs ?? []), f])
  const single = (k: string) => of(k)[0]
  const setSingle = (k: string, v: string) => { const f = single(k); f ? update(f.id, v) : add(manual(k, v)) }

  return (
    <div className="max-w-5xl">
      <PageHeader title="Your background" sub="Upload your CV or paste it. Check what we read, fix anything wrong, answer three short questions, then confirm. Only confirmed facts are ever used in an email." />

      {current && !facts && (
        <Card className="mb-5" title={<>Confirmed profile <Badge tone="accent">v{current.profile.version}</Badge></>} action={<span className="text-[12px] text-faint">{current.profile.source_name} · {current.profile.created_at}</span>}>
          <p className="text-muted">{current.facts.length} facts in use: {current.profile.kernel.projects.length} projects, {current.profile.kernel.skills.length} skills, interests {current.profile.kernel.interests.join(', ') || 'none'}.</p>
          <p className="mt-1 text-muted">Import again to create v{current.profile.version + 1}. Drafts keep pointing at the version that produced them.</p>
        </Card>
      )}

      <Card className="mb-5" title="1 · Add your CV">
        <div className="grid gap-4 md:grid-cols-2">
          <label className={cx('flex cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed border-line bg-sunken px-4 py-8 text-center hover:border-accent', busy === 'parse' && 'opacity-60')}>
            <input type="file" accept="application/pdf" className="sr-only" disabled={!!busy} onChange={(e) => e.target.files?.[0] && parse(e.target.files[0])} />
            <span className="font-medium">{busy === 'parse' ? <><Spinner /> Reading…</> : 'Upload a PDF'}</span>
            <span className="mt-1 text-[12px] text-faint">Single-column CVs read best. The file stays on this machine.</span>
          </label>
          <div className="flex flex-col gap-2">
            <textarea className={cx(input, 'min-h-[110px] flex-1')} placeholder="…or paste your CV or profile text" value={paste} onChange={(e) => setPaste(e.target.value)} />
            <Button disabled={!paste.trim() || !!busy} onClick={() => parse()}>Read pasted text</Button>
          </div>
        </div>
        {error && <p className="mt-3 rounded-md bg-bad-soft px-3 py-2 text-bad">{error}</p>}
      </Card>

      {facts && (
        <>
          <Card className="mb-5" title={<>2 · What we read <span className="font-normal text-faint">from {source}</span></>}
            action={missing.length ? <Badge tone="warn">not found: {missing.join(', ')}</Badge> : <Badge tone="good">all core fields found</Badge>}>
            <div className="grid gap-5 lg:grid-cols-2">
              <Group title="You">
                {(['name', 'location', 'phone', 'email'] as const).map((k) => (
                  <label key={k} className="block">
                    <span className="mb-0.5 flex justify-between text-[12px] text-muted"><span className="capitalize">{k}{k === 'phone' && ' (used in your email footer)'}</span>{single(k) && <Origin f={single(k)} />}</span>
                    <input className={input} value={single(k)?.value ?? ''} onChange={(e) => setSingle(k, e.target.value)} />
                  </label>
                ))}
              </Group>

              <Group title="Links" onAdd={() => add(manual('link', { label: 'portfolio', url: '' }))}>
                {of('link').map((f) => (
                  <Row key={f.id} f={f} onRemove={() => remove(f.id)}>
                    <div className="flex gap-2">
                      <select className={cx(input, 'w-32')} value={f.value.label} onChange={(e) => update(f.id, { ...f.value, label: e.target.value })}>
                        {['portfolio', 'github', 'linkedin', 'site'].map((l) => <option key={l}>{l}</option>)}
                      </select>
                      <input className={input} value={f.value.url} onChange={(e) => update(f.id, { ...f.value, url: e.target.value })} />
                    </div>
                  </Row>
                ))}
              </Group>

              <Group title="Education" onAdd={() => add(manual('education', { institution: '', degree: '', dates: '' }))}>
                {of('education').map((f) => (
                  <Row key={f.id} f={f} onRemove={() => remove(f.id)}>
                    <input className={input} placeholder="Institution" value={f.value.institution} onChange={(e) => update(f.id, { ...f.value, institution: e.target.value })} />
                    <div className="mt-1.5 flex gap-2">
                      <input className={input} placeholder="Degree" value={f.value.degree} onChange={(e) => update(f.id, { ...f.value, degree: e.target.value })} />
                      <input className={cx(input, 'w-44')} placeholder="Dates" value={f.value.dates} onChange={(e) => update(f.id, { ...f.value, dates: e.target.value })} />
                    </div>
                  </Row>
                ))}
              </Group>

              <Group title="Past companies" onAdd={() => add(manual('experience', { role: '', company: '', dates: '' }))}>
                {of('experience').map((f) => (
                  <Row key={f.id} f={f} onRemove={() => remove(f.id)}>
                    <div className="flex gap-2">
                      <input className={input} placeholder="Role" value={f.value.role} onChange={(e) => update(f.id, { ...f.value, role: e.target.value })} />
                      <input className={input} placeholder="Company" value={f.value.company} onChange={(e) => update(f.id, { ...f.value, company: e.target.value })} />
                    </div>
                    <input className={cx(input, 'mt-1.5')} placeholder="Dates" value={f.value.dates} onChange={(e) => update(f.id, { ...f.value, dates: e.target.value })} />
                  </Row>
                ))}
              </Group>
            </div>

            <div className="mt-6">
              <Group title="Projects (these become the proof line; each needs a link so the claim can be checked)" onAdd={() => add(manual('project', { name: '', summary: '', url: '', repo: '', stack: [], themes: [], details: [] }))}>
                <div className="grid gap-3 lg:grid-cols-2">
                  {of('project').map((f) => (
                    <Row key={f.id} f={f} onRemove={() => remove(f.id)} boxed>
                      <div className="flex gap-2">
                        <input className={cx(input, 'w-40 font-medium')} placeholder="Name" value={f.value.name} onChange={(e) => update(f.id, { ...f.value, name: e.target.value })} />
                        <input className={input} placeholder="What it is, in a few words" value={f.value.summary} onChange={(e) => update(f.id, { ...f.value, summary: e.target.value })} />
                      </div>
                      <div className="mt-1.5 flex gap-2">
                        <select aria-label="your part in this project" title="The email says “i <this> <project>”, so pick what is true" className={cx(input, 'w-32')} value={f.value.role ?? 'built'} onChange={(e) => update(f.id, { ...f.value, role: e.target.value })}>
                          {['built', 'co-built', 'worked on', 'led'].map((r) => <option key={r}>{r}</option>)}
                        </select>
                        <input className={cx(input, !f.value.url && !f.value.repo && 'border-warn')} placeholder="Link (live site or repo)" value={f.value.url || f.value.repo} onChange={(e) => update(f.id, { ...f.value, url: e.target.value })} />
                      </div>
                      <div className="mt-2 flex flex-wrap gap-1">
                        {THEMES.map((t) => {
                          const on = f.value.themes?.includes(t)
                          return <button key={t} onClick={() => update(f.id, { ...f.value, themes: on ? f.value.themes.filter((x: string) => x !== t) : [...(f.value.themes ?? []), t] })}
                            className={cx('rounded-full border px-2 py-0.5 text-[11px]', on ? 'border-accent bg-accent-soft text-accent' : 'border-line text-faint hover:text-ink')}>{t}</button>
                        })}
                      </div>
                    </Row>
                  ))}
                </div>
              </Group>
            </div>

            <div className="mt-6 grid gap-5 lg:grid-cols-2">
              <ChipGroup title="Skills" facts={of('skill')} onRemove={remove} onAdd={(v) => add(manual('skill', v))} />
              <div>
                <ChipGroup title="Interests" facts={of('interest')} onRemove={remove} onAdd={(v) => add(manual('interest', v))} suggestions={THEMES} />
                <p className="mt-1.5 text-[12px] text-faint">Interests marked inferred came from your projects. Remove any that are not true.</p>
              </div>
            </div>
            {of('award').length > 0 && (
              <div className="mt-6">
                <Group title="Awards and activities">
                  {of('award').map((f) => (
                    <Row key={f.id} f={f} onRemove={() => remove(f.id)}>
                      <input className={input} value={f.value} onChange={(e) => update(f.id, e.target.value)} />
                    </Row>
                  ))}
                </Group>
              </div>
            )}
          </Card>

          <Card className="mb-5" title="3 · A few answers">
            <div className="grid gap-4 md:grid-cols-3">
              {questions.map((q) => (
                <label key={q.id} className="block">
                  <span className="mb-1 block text-[13px] font-medium">{q.text}</span>
                  <textarea className={cx(input, 'min-h-[84px]')} value={answers[q.id] ?? ''} onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })} />
                </label>
              ))}
            </div>
          </Card>

          <Card className="mb-5" title="4 · What you want">
            <div className="grid gap-5 md:grid-cols-2">
              <div>
                <span className="mb-1.5 block text-[13px] font-medium">Areas you want to work in</span>
                <div className="flex flex-wrap gap-1.5">
                  {THEMES.map((t) => {
                    const on = prefs.themes.includes(t)
                    return <button key={t} aria-pressed={on} onClick={() => setPrefs({ ...prefs, themes: on ? prefs.themes.filter((x) => x !== t) : [...prefs.themes, t] })}
                      className={cx('rounded-full border px-2.5 py-1 text-[12px]', on ? 'border-accent bg-accent text-accent-ink' : 'border-line bg-surface hover:border-accent')}>{t}</button>
                  })}
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <label className="col-span-2 block"><span className="mb-1 block text-[13px] font-medium">Cities (comma separated)</span>
                  <input className={input} value={prefs.cities.join(', ')} onChange={(e) => setPrefs({ ...prefs, cities: e.target.value.split(',').map((s) => s.trim()).filter(Boolean) })} /></label>
                <label className="block"><span className="mb-1 block text-[13px] font-medium">Max team size</span>
                  <input type="number" className={input} value={prefs.max_team_size} onChange={(e) => setPrefs({ ...prefs, max_team_size: Number(e.target.value) })} /></label>
                <label className="block"><span className="mb-1 block text-[13px] font-medium">Pay floor (₹ / month)</span>
                  <input type="number" className={input} value={prefs.pay_floor_month} onChange={(e) => setPrefs({ ...prefs, pay_floor_month: Number(e.target.value) })} /></label>
                <label className="col-span-2 flex items-center gap-2"><input type="checkbox" checked={prefs.remote_ok} onChange={(e) => setPrefs({ ...prefs, remote_ok: e.target.checked })} /> Remote is fine</label>
              </div>
            </div>
          </Card>

          <div className="sticky bottom-0 -mx-4 flex flex-wrap items-center justify-end gap-3 border-t border-line bg-bg/95 px-4 py-3 backdrop-blur md:-mx-8 md:px-8">
            {error && <span className="text-bad">{error}</span>}
            <span className="text-[12px] text-muted">{facts.length} facts · confirming creates a new profile version</span>
            <Button variant="primary" disabled={!!busy || !single('name')?.value} onClick={confirm}>{busy === 'confirm' ? <><Spinner /> Saving…</> : 'Confirm and find people'}</Button>
          </div>
        </>
      )}
    </div>
  )
}

function Group({ title, children, onAdd }: { title: string; children: React.ReactNode; onAdd?: () => void }) {
  return (
    <div>
      <div className="mb-2 flex items-center justify-between">
        <h4 className="text-[12px] font-semibold uppercase tracking-wide text-faint">{title}</h4>
        {onAdd && <button className="text-[12px] font-medium text-accent hover:underline" onClick={onAdd}>+ Add</button>}
      </div>
      <div className="space-y-2.5">{children}</div>
    </div>
  )
}

function Row({ f, children, onRemove, boxed }: { f: Fact; children: React.ReactNode; onRemove: () => void; boxed?: boolean }) {
  return (
    <div className={cx(boxed && 'rounded-md border border-line p-2.5', f.inferred && 'ring-1 ring-warn/40 rounded-md')}>
      {children}
      <div className="mt-1 flex items-center justify-between"><Origin f={f} /><button className="text-[11.5px] text-faint hover:text-bad" onClick={onRemove}>Remove</button></div>
    </div>
  )
}

function ChipGroup({ title, facts, onRemove, onAdd, suggestions }: { title: string; facts: Fact[]; onRemove: (id: string) => void; onAdd: (v: string) => void; suggestions?: string[] }) {
  const [v, setV] = useState('')
  const have = new Set(facts.map((f) => String(f.value).toLowerCase()))
  return (
    <Group title={`${title} (${facts.length})`}>
      <div className="flex flex-wrap gap-1.5">
        {facts.map((f) => (
          <span key={f.id} title={f.origin.excerpt} className={cx('inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[12px]', f.inferred ? 'border-warn/50 bg-warn-soft' : 'border-line bg-sunken')}>
            {String(f.value)}
            <button aria-label={`remove ${f.value}`} className="text-faint hover:text-bad" onClick={() => onRemove(f.id)}>×</button>
          </span>
        ))}
      </div>
      <form className="mt-2 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (v.trim()) { onAdd(v.trim()); setV('') } }}>
        <input list={suggestions ? `${title}-list` : undefined} className={input} placeholder={`Add ${title.toLowerCase()}`} value={v} onChange={(e) => setV(e.target.value)} />
        {suggestions && <datalist id={`${title}-list`}>{suggestions.filter((s) => !have.has(s)).map((s) => <option key={s} value={s} />)}</datalist>}
        <Button type="submit">Add</Button>
      </form>
    </Group>
  )
}


