import { useState } from 'react'
import { Link, Navigate } from 'react-router-dom'
import {
  ACTION_LABELS, api, DECISION_TEXT, MONTHS, PURPOSE_LABELS, TYPE_OPTIONS,
  type Access, type AccessRequest, type Action, type Asset, type Decision, type Rule, type User,
} from '../api'
import { useAuth } from '../auth'
import { AccessPanel, DecisionBadge, ErrorBox, Loading } from '../components'
import { useApi } from '../hooks'

type Tab = 'requests' | 'rules' | 'labels' | 'test'
interface LabelDef { code: string; name: string; category: string }

/** Plain-English sentence for a rule, shown in the list and the live preview. */
export function summarizeRule(r: Pick<Rule, 'scope_type' | 'scope_value' | 'actions' | 'effect' | 'conditions' | 'override_labels'>): string {
  const c = r.conditions
  const who: string[] = []
  if (c.roles?.length) who.push(c.roles.join(' / ') + 's')
  if (c.membership === 'member') who.push('community members')
  if (c.membership === 'non_member') who.push('people outside the community')
  if (c.gender) who.push(c.gender === 'female' ? 'women' : 'men')
  if (c.initiated === true) who.push('initiated')
  if (c.initiated === false) who.push('not initiated')
  const subject = who.length ? who.join(', ') : 'Everyone'
  const when: string[] = []
  if (c.purposes?.length) when.push(`for ${c.purposes.join(' / ')} use`)
  if (c.months?.length) when.push(`in ${[...c.months].sort((a, b) => a - b).map((m) => MONTHS[m - 1]).join(', ')}`)
  const scope =
    r.scope_type === 'all' ? 'any record' :
    r.scope_type === 'asset_type' ? `${TYPE_OPTIONS.find((t) => t[0] === r.scope_value)?.[1] ?? r.scope_value} records` :
    r.scope_type === 'label' ? `records labelled ${r.scope_value}` :
    r.scope_type === 'keyword' ? `records mentioning "${r.scope_value}"` : `record #${r.scope_value}`
  const verb = r.effect === 'allow' ? 'may' : r.effect === 'deny' ? 'may NOT' : 'must ask first to'
  const acts = r.actions.map((a) => ACTION_LABELS[a].toLowerCase()).join(', ')
  return `${subject} ${verb} ${acts} on ${scope}${when.length ? ' ' + when.join(' ') : ''}.${r.override_labels && r.effect !== 'deny' ? ' (can relax TK Label protocols)' : ''}`
}

// ---------------------------------------------------------------- requests
function Requests() {
  const [status, setStatus] = useState<'pending' | 'all'>('pending')
  const { data, error, loading, reload } = useApi<AccessRequest[]>(`/requests/pending?status=${status}`)
  const [notes, setNotes] = useState<Record<number, string>>({})
  const [err, setErr] = useState<string | null>(null)
  const decide = async (id: number, approve: boolean) => {
    setErr(null)
    try {
      await api(`/requests/${id}/decision`, { body: { approve, note: notes[id] ?? '' } })
      reload()
    } catch (e) { setErr((e as Error).message) }
  }
  return (
    <div>
      <div className="row between">
        <h2>Access requests</h2>
        <select aria-label="Filter" value={status} onChange={(e) => setStatus(e.target.value as 'pending' | 'all')} style={{ width: 'auto' }}>
          <option value="pending">Waiting for you</option>
          <option value="all">All requests</option>
        </select>
      </div>
      <ErrorBox msg={error ?? err} />
      {loading && !data && <Loading />}
      {data?.length === 0 && <p className="card muted">Nothing here.</p>}
      <div className="grid">
        {data?.map((r) => (
          <div className="card" key={r.id}>
            <div className="row between">
              <Link to={`/assets/${r.asset.id}`}><strong>{r.asset.title}</strong></Link>
              <span className={`dec ${r.status === 'approved' ? 'allow' : r.status === 'rejected' ? 'deny' : 'require_approval'}`}>{r.status}</span>
            </div>
            <p className="small muted" style={{ margin: '4px 0' }}>
              {r.requester.name} ({r.requester.role}) wants to <strong>{ACTION_LABELS[r.action as Action]?.toLowerCase()}</strong> for <strong>{PURPOSE_LABELS[r.purpose as keyof typeof PURPOSE_LABELS]}</strong> · {new Date(r.created_at).toLocaleString()}
            </p>
            <blockquote style={{ margin: '6px 0', paddingLeft: 10, borderLeft: '3px solid var(--line)' }}>{r.justification}</blockquote>
            {r.status === 'pending' ? (
              <>
                <input type="text" placeholder="Note to the requester (optional)" value={notes[r.id] ?? ''} onChange={(e) => setNotes({ ...notes, [r.id]: e.target.value })} aria-label="Note" />
                <div className="spacer" />
                <div className="row">
                  <button className="primary" onClick={() => decide(r.id, true)}>Approve</button>
                  <button className="danger" onClick={() => decide(r.id, false)}>Decline</button>
                </div>
              </>
            ) : (
              <p className="small muted">Decided by {r.decided_by}{r.steward_note ? `: "${r.steward_note}"` : ''}</p>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------- rules
interface Draft {
  name: string
  scope_type: string
  scope_value: string
  actions: Action[]
  effect: Decision
  roles: string[]
  membership: string
  gender: string
  initiated: string
  purposes: string[]
  months: number[]
  priority: number
  override_labels: boolean
  note: string
}
const EMPTY: Draft = {
  name: '', scope_type: 'all', scope_value: '', actions: ['view_media'], effect: 'require_approval', roles: [], membership: 'any',
  gender: '', initiated: '', purposes: [], months: [], priority: 20, override_labels: false, note: '',
}
const toggle = <T,>(arr: T[], v: T) => (arr.includes(v) ? arr.filter((x) => x !== v) : [...arr, v])

function draftToBody(d: Draft) {
  const conditions: Rule['conditions'] = {}
  if (d.roles.length) conditions.roles = d.roles
  if (d.membership !== 'any') conditions.membership = d.membership
  if (d.gender) conditions.gender = d.gender
  if (d.initiated) conditions.initiated = d.initiated === 'yes'
  if (d.purposes.length) conditions.purposes = d.purposes
  if (d.months.length) conditions.months = d.months
  return {
    name: d.name, scope_type: d.scope_type, scope_value: d.scope_value, actions: d.actions, effect: d.effect,
    conditions, priority: d.priority, active: true, override_labels: d.override_labels, note: d.note,
  }
}

function Rules({ cid }: { cid: number }) {
  const { data, error, reload } = useApi<Rule[]>(`/communities/${cid}/rules`)
  const labels = useApi<LabelDef[]>('/labels')
  const [d, setD] = useState<Draft>(EMPTY)
  const [err, setErr] = useState<string | null>(null)
  const body = draftToBody(d)
  const run = async (fn: () => Promise<unknown>) => {
    setErr(null)
    try { await fn(); reload() } catch (e) { setErr((e as Error).message) }
  }
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD({ ...d, [k]: v })

  return (
    <div className="grid" style={{ gridTemplateColumns: 'repeat(auto-fit,minmax(340px,1fr))' }}>
      <section>
        <h2>Your rules</h2>
        <p className="small muted">Deny rules always win. Otherwise the highest-priority matching rule applies. A rule can tighten TK Label protocols freely; relaxing them needs the explicit override switch.</p>
        <ErrorBox msg={error} />
        <div className="grid">
          {data?.map((r) => (
            <div className="card" key={r.id} style={{ opacity: r.active ? 1 : 0.55 }}>
              <div className="row between">
                <strong>{r.name}</strong>
                <DecisionBadge d={r.effect} />
              </div>
              <p className="small" style={{ margin: '4px 0' }}>{summarizeRule(r)}</p>
              {r.note && <p className="small muted" style={{ margin: 0 }}>Why: {r.note}</p>}
              <div className="row" style={{ marginTop: 6 }}>
                <span className="chip">priority {r.priority}</span>
                <button className="ghost small" onClick={() => run(() => api(`/communities/${cid}/rules/${r.id}`, { method: 'PUT', body: { ...r, active: !r.active } }))}>{r.active ? 'Switch off' : 'Switch on'}</button>
                <button className="danger small" onClick={() => run(() => api(`/communities/${cid}/rules/${r.id}`, { method: 'DELETE' }))}>Delete</button>
              </div>
            </div>
          ))}
          {data?.length === 0 && <p className="card muted">No rules yet. Records are governed by TK Label defaults alone.</p>}
        </div>
      </section>

      <form className="card" onSubmit={(e) => { e.preventDefault(); run(async () => { await api(`/communities/${cid}/rules`, { body }); setD(EMPTY) }) }}>
        <h2>New rule</h2>
        <label className="f" htmlFor="rn">Name</label>
        <input id="rn" type="text" value={d.name} onChange={(e) => set('name', e.target.value)} required minLength={3} placeholder="e.g. Researchers need approval to download" />

        <label className="f" htmlFor="rs">Applies to</label>
        <select id="rs" value={d.scope_type} onChange={(e) => setD({ ...d, scope_type: e.target.value, scope_value: '' })}>
          <option value="all">All our records</option>
          <option value="asset_type">A kind of record</option>
          <option value="label">Records with a TK Label</option>
          <option value="keyword">Records mentioning a word</option>
          <option value="asset">One record (by id)</option>
        </select>
        {d.scope_type === 'asset_type' && (
          <select aria-label="Kind" value={d.scope_value} onChange={(e) => set('scope_value', e.target.value)} required>
            <option value="">Choose…</option>
            {TYPE_OPTIONS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        )}
        {d.scope_type === 'label' && (
          <select aria-label="Label" value={d.scope_value} onChange={(e) => set('scope_value', e.target.value)} required>
            <option value="">Choose…</option>
            {labels.data?.map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
          </select>
        )}
        {(d.scope_type === 'keyword' || d.scope_type === 'asset') && (
          <input type="text" aria-label="Value" value={d.scope_value} onChange={(e) => set('scope_value', e.target.value)} required placeholder={d.scope_type === 'asset' ? 'Record id, e.g. 123' : 'e.g. harvest'} />
        )}

        <span className="f" style={{ display: 'block', fontSize: '.85rem', fontWeight: 600, marginTop: 10 }}>Actions</span>
        <div className="checks">
          {(['view_metadata', 'view_media', 'download', 'reuse'] as Action[]).map((a) => (
            <label key={a}><input type="checkbox" checked={d.actions.includes(a)} onChange={() => set('actions', toggle(d.actions, a))} />{ACTION_LABELS[a]}</label>
          ))}
        </div>

        <label className="f" htmlFor="re">Then</label>
        <select id="re" value={d.effect} onChange={(e) => set('effect', e.target.value as Decision)}>
          {(['allow', 'require_approval', 'deny'] as Decision[]).map((x) => <option key={x} value={x}>{DECISION_TEXT[x]}</option>)}
        </select>

        <h3 style={{ marginTop: 14 }}>For whom? (leave blank for everyone)</h3>
        <span className="small muted">Roles</span>
        <div className="checks">
          {['researcher', 'member', 'steward', 'admin'].map((r) => (
            <label key={r}><input type="checkbox" checked={d.roles.includes(r)} onChange={() => set('roles', toggle(d.roles, r))} />{r}</label>
          ))}
        </div>
        <div className="row" style={{ marginTop: 8 }}>
          <div style={{ flex: 1, minWidth: 130 }}>
            <label className="f" htmlFor="rm">Membership</label>
            <select id="rm" value={d.membership} onChange={(e) => set('membership', e.target.value)}>
              <option value="any">Anyone</option><option value="member">Community members</option><option value="non_member">Outsiders</option>
            </select>
          </div>
          <div style={{ flex: 1, minWidth: 110 }}>
            <label className="f" htmlFor="rg">Gender (customary law)</label>
            <select id="rg" value={d.gender} onChange={(e) => set('gender', e.target.value)}>
              <option value="">Any</option><option value="female">Women</option><option value="male">Men</option>
            </select>
          </div>
          <div style={{ flex: 1, minWidth: 110 }}>
            <label className="f" htmlFor="ri">Initiation</label>
            <select id="ri" value={d.initiated} onChange={(e) => set('initiated', e.target.value)}>
              <option value="">Any</option><option value="yes">Initiated</option><option value="no">Not initiated</option>
            </select>
          </div>
        </div>
        <span className="small muted" style={{ display: 'block', marginTop: 8 }}>Purpose</span>
        <div className="checks">
          {(Object.keys(PURPOSE_LABELS) as (keyof typeof PURPOSE_LABELS)[]).map((p) => (
            <label key={p}><input type="checkbox" checked={d.purposes.includes(p)} onChange={() => set('purposes', toggle(d.purposes, p))} />{PURPOSE_LABELS[p]}</label>
          ))}
        </div>
        <span className="small muted" style={{ display: 'block', marginTop: 8 }}>Only in these months</span>
        <div className="checks">
          {MONTHS.map((m, i) => (
            <label key={m}><input type="checkbox" checked={d.months.includes(i + 1)} onChange={() => set('months', toggle(d.months, i + 1))} />{m}</label>
          ))}
        </div>

        <div className="row" style={{ marginTop: 10 }}>
          <div style={{ width: 120 }}>
            <label className="f" htmlFor="rp">Priority</label>
            <input id="rp" type="number" value={d.priority} onChange={(e) => set('priority', Number(e.target.value))} />
          </div>
        </div>
        {d.effect !== 'deny' && (
          <label className="checks" style={{ marginTop: 10 }}>
            <input type="checkbox" checked={d.override_labels} onChange={(e) => set('override_labels', e.target.checked)} />
            <span className="small">Allow this rule to <strong>relax</strong> TK Label protocols (use with care)</span>
          </label>
        )}
        <label className="f" htmlFor="rnote">Why (shown in the audit trail)</label>
        <input id="rnote" type="text" value={d.note} onChange={(e) => set('note', e.target.value)} />

        <div className="notice" style={{ marginTop: 12 }}><strong>Preview:</strong> {summarizeRule(body)}</div>
        <ErrorBox msg={err} />
        <button className="primary" disabled={d.actions.length === 0}>Save rule</button>
      </form>
    </div>
  )
}

// ---------------------------------------------------------------- bulk labels
function BulkLabels({ cid }: { cid: number }) {
  const labels = useApi<LabelDef[]>('/labels')
  const [code, setCode] = useState('')
  const [type, setType] = useState('')
  const [kw, setKw] = useState('')
  const [text, setText] = useState('')
  const [months, setMonths] = useState<number[]>([])
  const [msg, setMsg] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const run = async (remove: boolean) => {
    setErr(null); setMsg(null)
    try {
      const r = await api<{ changed: number }>(`/communities/${cid}/bulk-label`, { body: { code, remove, asset_type: type, keyword: kw, custom_text: text, months: code === 'tk-seasonal' && months.length ? months : null } })
      setMsg(`${remove ? 'Removed from' : 'Applied to'} ${r.changed} records.`)
    } catch (e) { setErr((e as Error).message) }
  }
  return (
    <section className="card" style={{ maxWidth: 640 }}>
      <h2>Label many records at once</h2>
      <p className="small muted">For example: mark every oral history that mentions "harvest" as TK Seasonal. Choose at least a kind or a keyword.</p>
      <label className="f" htmlFor="bl">TK Label</label>
      <select id="bl" value={code} onChange={(e) => setCode(e.target.value)}>
        <option value="">Choose…</option>
        {labels.data?.map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
      </select>
      <label className="f" htmlFor="bt">Kind of record</label>
      <select id="bt" value={type} onChange={(e) => setType(e.target.value)}>
        <option value="">Any kind</option>
        {TYPE_OPTIONS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
      </select>
      <label className="f" htmlFor="bk">Mentioning the word</label>
      <input id="bk" type="text" value={kw} onChange={(e) => setKw(e.target.value)} />
      <label className="f" htmlFor="btxt">Community's own wording (optional)</label>
      <textarea id="btxt" value={text} onChange={(e) => setText(e.target.value)} />
      {code === 'tk-seasonal' && (
        <div className="checks">
          {MONTHS.map((m, i) => <label key={m}><input type="checkbox" checked={months.includes(i + 1)} onChange={() => setMonths(toggle(months, i + 1))} />{m}</label>)}
        </div>
      )}
      <ErrorBox msg={err} />
      {msg && <div className="okmsg">{msg}</div>}
      <div className="spacer" />
      <div className="row">
        <button className="primary" disabled={!code || (!type && !kw.trim())} onClick={() => run(false)}>Apply label</button>
        <button className="danger" disabled={!code || (!type && !kw.trim())} onClick={() => run(true)}>Remove label</button>
      </div>
    </section>
  )
}

// ---------------------------------------------------------------- test as
function TestAs({ cid }: { cid: number }) {
  const demo = useApi<{ users: User[] }>('/auth/demo-users')
  const [q, setQ] = useState('')
  const results = useApi<{ items: Asset[] }>(`/assets?community=${cid}&page_size=12${q ? `&q=${encodeURIComponent(q)}` : ''}`)
  const [assetId, setAssetId] = useState<number | null>(null)
  const [username, setUsername] = useState('')
  const [purpose, setPurpose] = useState('research')
  const [month, setMonth] = useState(0)
  const [out, setOut] = useState<{ as: { display_name: string; role: string }; access: Access } | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const run = async () => {
    setErr(null)
    try {
      setOut(await api(`/communities/${cid}/simulate`, { body: { asset_id: assetId, username, purpose, month: month || null } }))
    } catch (e) { setErr((e as Error).message) }
  }
  return (
    <div className="grid" style={{ gridTemplateColumns: 'repeat(auto-fit,minmax(320px,1fr))' }}>
      <section className="card">
        <h2>Test as someone else</h2>
        <p className="small muted">See exactly what a person would be allowed to do with one of your records, before you publish a rule.</p>
        <label className="f" htmlFor="tq">Find a record</label>
        <input id="tq" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search your records…" />
        <ul style={{ listStyle: 'none', padding: 0, maxHeight: 220, overflow: 'auto' }}>
          {results.data?.items.map((a) => (
            <li key={a.id}>
              <button className="ghost" style={{ width: '100%', textAlign: 'left', fontWeight: assetId === a.id ? 700 : 400, border: assetId === a.id ? '1px solid var(--brand)' : '1px solid transparent' }} onClick={() => setAssetId(a.id)}>{a.title}</button>
            </li>
          ))}
        </ul>
        <label className="f" htmlFor="tu">Test as</label>
        <select id="tu" value={username} onChange={(e) => setUsername(e.target.value)}>
          <option value="">Anonymous visitor</option>
          {demo.data?.users.map((u) => <option key={u.username} value={u.username}>{u.display_name}</option>)}
        </select>
        <label className="f" htmlFor="tp">Purpose</label>
        <select id="tp" value={purpose} onChange={(e) => setPurpose(e.target.value)}>
          {Object.entries(PURPOSE_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <label className="f" htmlFor="tm">Month</label>
        <select id="tm" value={month} onChange={(e) => setMonth(Number(e.target.value))}>
          <option value={0}>Today</option>
          {MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}
        </select>
        <div className="spacer" />
        <button className="primary" disabled={!assetId} onClick={run}>Show decision</button>
        <ErrorBox msg={err} />
      </section>
      <section className="card">
        <h3>{out ? `Result for ${out.as.display_name}` : 'Result'}</h3>
        {out ? <AccessPanel access={out.access} /> : <p className="muted">Choose a record and a person.</p>}
      </section>
    </div>
  )
}

// ---------------------------------------------------------------- page
export default function Dashboard() {
  const { user, ready } = useAuth()
  const [tab, setTab] = useState<Tab>('requests')
  if (!ready) return <Loading />
  if (!user || (user.role !== 'steward' && user.role !== 'admin')) return <Navigate to="/login" replace />
  const cid = user.community_id
  const tabs: [Tab, string][] = [['requests', 'Requests'], ...(cid ? ([['rules', 'Rules'], ['labels', 'Bulk labels'], ['test', 'Test as…']] as [Tab, string][]) : [])]
  return (
    <div>
      <h1>{cid ? `${user.community} steward desk` : 'Repository administration'}</h1>
      {!cid && <p className="muted">The administrator has no authority over community-governed records. You can only handle requests for items still awaiting a community claim.</p>}
      <div className="tabs" role="tablist">
        {tabs.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>{l}</button>)}
      </div>
      {tab === 'requests' && <Requests />}
      {tab === 'rules' && cid && <Rules cid={cid} />}
      {tab === 'labels' && cid && <BulkLabels cid={cid} />}
      {tab === 'test' && cid && <TestAs cid={cid} />}
    </div>
  )
}
