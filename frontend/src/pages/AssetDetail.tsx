import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ACTION_LABELS, api, MONTHS, PURPOSE_LABELS, type Action, type Asset, type Purpose,
} from '../api'
import { AccessPanel, ErrorBox, LabelBadge, Loading, seasonText } from '../components'
import { useApi } from '../hooks'
import { useAuth } from '../auth'

interface Granted {
  source_url: string
  embed_url: string | null
  licence: string
  attribution: string
  advisories: string[]
}
interface LabelDef { code: string; name: string; category: string }

function RequestForm({ asset, action, purpose, onDone }: { asset: Asset; action: Action; purpose: Purpose; onDone: () => void }) {
  const [text, setText] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  return (
    <form
      className="card"
      onSubmit={async (e) => {
        e.preventDefault()
        setBusy(true)
        setErr(null)
        try {
          await api(`/assets/${asset.id}/requests`, { body: { action, purpose, justification: text } })
          onDone()
        } catch (x) {
          setErr((x as Error).message)
        } finally {
          setBusy(false)
        }
      }}
    >
      <strong>Ask the {asset.community?.name ?? 'repository'} community: {ACTION_LABELS[action].toLowerCase()}</strong>
      <label className="f" htmlFor="why">Who are you, and how will you use this? (purpose: {PURPOSE_LABELS[purpose]})</label>
      <textarea id="why" value={text} onChange={(e) => setText(e.target.value)} required minLength={15} />
      <ErrorBox msg={err} />
      <button className="primary" disabled={busy}>Send request to steward</button>
    </form>
  )
}

function ManageLabels({ asset, reload }: { asset: Asset; reload: () => void }) {
  const defs = useApi<LabelDef[]>('/labels')
  const [code, setCode] = useState('')
  const [text, setText] = useState('')
  const [months, setMonths] = useState<number[]>([])
  const [err, setErr] = useState<string | null>(null)
  const run = async (fn: () => Promise<unknown>) => {
    setErr(null)
    try {
      await fn()
      reload()
    } catch (x) {
      setErr((x as Error).message)
    }
  }
  return (
    <section className="card" aria-label="Steward: manage labels">
      <h3>Steward: manage labels</h3>
      <p className="small muted">Labels you apply here are recorded as community-applied and logged in the audit trail.</p>
      <label className="f" htmlFor="lbl">Add or update a label</label>
      <select id="lbl" value={code} onChange={(e) => setCode(e.target.value)}>
        <option value="">Choose a TK Label…</option>
        {['provenance', 'protocol', 'permission'].map((cat) => (
          <optgroup key={cat} label={cat[0].toUpperCase() + cat.slice(1)}>
            {defs.data?.filter((d) => d.category === cat).map((d) => <option key={d.code} value={d.code}>{d.name}</option>)}
          </optgroup>
        ))}
      </select>
      <label className="f" htmlFor="ctext">Community's own wording (optional)</label>
      <textarea id="ctext" value={text} onChange={(e) => setText(e.target.value)} placeholder="Explain this label in your community's words…" />
      {code === 'tk-seasonal' && (
        <>
          <span className="f" style={{ display: 'block', fontSize: '.85rem', fontWeight: 600, marginTop: 8 }}>Open in these months</span>
          <div className="checks">
            {MONTHS.map((m, i) => (
              <label key={m}><input type="checkbox" checked={months.includes(i + 1)} onChange={(e) => setMonths(e.target.checked ? [...months, i + 1] : months.filter((x) => x !== i + 1))} />{m}</label>
            ))}
          </div>
        </>
      )}
      <div className="spacer" />
      <button className="primary" disabled={!code} onClick={() => run(() => api(`/assets/${asset.id}/labels`, { body: { code, custom_text: text, months: code === 'tk-seasonal' && months.length ? months : null } }))}>Apply label</button>
      <ErrorBox msg={err} />
    </section>
  )
}

export default function AssetDetail() {
  const { id } = useParams()
  const { user } = useAuth()
  const [purpose, setPurpose] = useState<Purpose>('research')
  const [month, setMonth] = useState<number>(0)
  const [reqAction, setReqAction] = useState<Action | null>(null)
  const [granted, setGranted] = useState<Granted | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const { data: a, error, loading, reload } = useApi<Asset>(`/assets/${id}?purpose=${purpose}${month ? `&month=${month}` : ''}`, [user?.id])

  if (loading && !a) return <Loading />
  if (error || !a) return <ErrorBox msg={error ?? 'Not found'} />
  const dec = a.access!.decisions

  const use = async (action: 'view_media' | 'download') => {
    setErr(null)
    setGranted(null)
    try {
      const g = await api<Granted>(`/assets/${a.id}/access`, { body: { action, purpose } })
      setGranted(g)
      if (action === 'download') window.open(g.source_url, '_blank', 'noopener')
    } catch (x) {
      setErr((x as Error).message)
    }
  }
  const needs = (['view_media', 'download', 'reuse'] as Action[]).filter((x) => dec[x].decision === 'require_approval')
  const myPending = (act: string) => a.my_requests?.find((r) => r.action === act && r.status === 'pending')

  return (
    <div className="detail">
      <div className="grid">
        <section className="card">
          <div className="chips" style={{ marginBottom: 8 }}>
            <span className="chip">{a.asset_type_label}</span>
            <span className="chip">{a.media_type}</span>
            {a.community ? <Link className="chip" to={`/communities/${a.community.id}`}>{a.community.name}</Link> : <span className="chip">Awaiting community claim</span>}
          </div>
          <h1>{a.title}</h1>
          <p style={{ whiteSpace: 'pre-wrap' }}>{a.description || <span className="muted">No description in the source record.</span>}</p>
          {a.redacted && a.redacted.length > 0 && <div className="notice">Some details are withheld because of the labels below. Request access to see more.</div>}
          <dl className="kv">
            {a.creators && (<><dt>Creator</dt><dd>{a.creators}</dd></>)}
            {a.year && (<><dt>Year</dt><dd>{a.year}</dd></>)}
            {a.state && (<><dt>State / UT</dt><dd>{a.state}</dd></>)}
            {a.place && (<><dt>Place</dt><dd>{a.place}</dd></>)}
            {a.language && (<><dt>Language</dt><dd>{a.language}</dd></>)}
            {a.extent && (<><dt>Duration</dt><dd>{a.extent}</dd></>)}
            <dt>Held by</dt><dd>{a.institution}</dd>
            <dt>Source licence</dt><dd>{a.licence}</dd>
            {a.also_communities && a.also_communities.length > 0 && (<><dt>Also relevant to</dt><dd>{a.also_communities.join(', ')}</dd></>)}
          </dl>
          {a.keywords.length > 0 && (
            <div className="chips" style={{ marginTop: 10 }}>{a.keywords.map((k) => <span className="chip" key={k}>{k}</span>)}</div>
          )}
        </section>

        <section className="card" aria-label="TK Labels">
          <h2>TK Labels on this record</h2>
          {a.labels.length === 0 && <p className="muted">No community labels yet. Without labels the repository applies only its baseline rules.</p>}
          {a.labels.map((l) => (
            <div className="labelbox" key={l.code} style={{ borderLeftColor: l.colour }}>
              <div className="row between">
                <LabelBadge label={l} />
                <span className="chip" title={l.source === 'demo-seed' ? 'Illustrative label added by the project team; not a real community decision' : 'Applied by the community steward'}>
                  {l.source === 'demo-seed' ? 'demo seed' : `community: ${l.applied_by}`}
                </span>
              </div>
              <p className="small" style={{ margin: '6px 0 0' }}>{l.custom_text || l.description}</p>
              {l.params.months && <p className="small muted" style={{ margin: 0 }}>Open: {seasonText(l.params.months)}</p>}
            </div>
          ))}
          <p className="small muted">Badges are a project design, not the official Local Contexts icons. Get official Labels from the Local Contexts Hub.</p>
        </section>

        {a.can_manage && <ManageLabels asset={a} reload={reload} />}
        {!a.community && user?.role === 'steward' && (
          <button onClick={async () => { await api(`/assets/${a.id}/claim`, { method: 'POST' }); reload() }}>Claim this item for {user.community}</button>
        )}
      </div>

      <aside className="grid">
        <section className="card">
          <h2>What can you do?</h2>
          {!user && <p className="small muted">You are a public visitor. <Link to="/login">Log in</Link> as a demo persona to see how decisions change.</p>}
          {user && <p className="small muted">As <strong>{user.display_name}</strong> ({user.role}).</p>}
          <label className="f" htmlFor="purpose">My purpose</label>
          <select id="purpose" value={purpose} onChange={(e) => setPurpose(e.target.value as Purpose)}>
            {(Object.keys(PURPOSE_LABELS) as Purpose[]).map((p) => <option key={p} value={p}>{PURPOSE_LABELS[p]}</option>)}
          </select>
          <label className="f" htmlFor="month">Pretend it is… (to preview seasonal labels)</label>
          <select id="month" value={month} onChange={(e) => setMonth(Number(e.target.value))}>
            <option value={0}>Today</option>
            {MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}
          </select>
          <div className="spacer" />
          <AccessPanel access={a.access!} />
        </section>

        <section className="card">
          <h3>Use this record</h3>
          <div className="row">
            <button className="primary" disabled={dec.view_media.decision !== 'allow'} onClick={() => use('view_media')}>Open {a.media_type === 'text' ? 'document' : a.media_type}</button>
            <button disabled={dec.download.decision !== 'allow'} onClick={() => use('download')}>Download</button>
          </div>
          <p className="small muted">Every attempt is recorded in the community's audit log.</p>
          <ErrorBox msg={err} />
          {granted && (
            <div className="okmsg">
              <p><strong>Access granted.</strong> {granted.attribution}</p>
              {granted.embed_url && a.media_type !== 'text' && (
                <iframe title={a.title} src={granted.embed_url} width="100%" height={a.media_type === 'audio' ? 140 : 260} style={{ border: 0 }} allowFullScreen />
              )}
              <p><a href={granted.source_url} target="_blank" rel="noopener noreferrer">Open original record on the Internet Archive ↗</a></p>
              <p className="small">Licence: {granted.licence}</p>
              {granted.advisories.map((n, i) => <div className="notice" key={i}>{n}</div>)}
            </div>
          )}
          {needs.length > 0 && user && (
            <>
              <h3>Request approval</h3>
              <div className="row">
                {needs.map((n) => myPending(n)
                  ? <span className="chip" key={n}>{ACTION_LABELS[n]}: request pending</span>
                  : <button key={n} onClick={() => setReqAction(n)}>{ACTION_LABELS[n]}…</button>)}
              </div>
            </>
          )}
          {needs.length > 0 && !user && <p className="small"><Link to="/login">Log in</Link> to request approval from the community.</p>}
          {notice && <div className="okmsg">{notice}</div>}
        </section>
        {reqAction && <RequestForm asset={a} action={reqAction} purpose={purpose} onDone={() => { setReqAction(null); setNotice('Request sent. You can follow it under "My requests".'); reload() }} />}
      </aside>
    </div>
  )
}
