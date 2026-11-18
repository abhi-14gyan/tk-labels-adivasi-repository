import { Link, Navigate } from 'react-router-dom'
import { ACTION_LABELS, PURPOSE_LABELS, type AccessRequest, type Action } from '../api'
import { useAuth } from '../auth'
import { ErrorBox, LabelBadge, Loading } from '../components'
import { useApi } from '../hooks'

export function MyRequests() {
  const { user, ready } = useAuth()
  const { data, error, loading } = useApi<AccessRequest[]>(user ? '/requests/mine' : null, [user?.id])
  if (!ready) return <Loading />
  if (!user) return <Navigate to="/login" replace />
  return (
    <div>
      <h1>My requests</h1>
      <ErrorBox msg={error} />
      {loading && <Loading />}
      {data?.length === 0 && <p className="card muted">You have not asked for access to anything yet. Open a record that says "Needs approval" to send a request.</p>}
      <div className="grid">
        {data?.map((r) => (
          <div className="card" key={r.id}>
            <div className="row between">
              <Link to={`/assets/${r.asset.id}`}><strong>{r.asset.title}</strong></Link>
              <span className={`dec ${r.status === 'approved' ? 'allow' : r.status === 'rejected' ? 'deny' : 'require_approval'}`}>{r.status}</span>
            </div>
            <p className="small muted" style={{ margin: '4px 0' }}>
              {ACTION_LABELS[r.action as Action]} · {PURPOSE_LABELS[r.purpose as keyof typeof PURPOSE_LABELS]} · {new Date(r.created_at).toLocaleDateString()}
            </p>
            {r.steward_note && <p className="small">Steward's note: "{r.steward_note}"</p>}
          </div>
        ))}
      </div>
    </div>
  )
}

interface AuditRow {
  id: number
  at: string
  actor: string
  event: string
  decision: string
  asset_id: number | null
  asset_title: string | null
  detail: unknown
}

export function AuditLog() {
  const { user, ready } = useAuth()
  const ok = user && (user.role === 'steward' || user.role === 'admin')
  const { data, error, loading } = useApi<AuditRow[]>(ok ? '/audit?limit=200' : null, [user?.id])
  if (!ready) return <Loading />
  if (!ok) return <Navigate to="/login" replace />
  return (
    <div>
      <h1>Audit trail</h1>
      <p className="muted">Every access attempt, label change, rule change and request decision involving {user.role === 'steward' ? `${user.community} heritage` : 'unclaimed records'}.</p>
      <ErrorBox msg={error} />
      {loading && <Loading />}
      <div className="card" style={{ overflowX: 'auto' }}>
        <table>
          <thead><tr><th>When</th><th>Who</th><th>What</th><th>Outcome</th><th>Record</th><th>Details</th></tr></thead>
          <tbody>
            {data?.map((r) => (
              <tr key={r.id}>
                <td>{new Date(r.at).toLocaleString()}</td>
                <td>{r.actor}</td>
                <td>{r.event}</td>
                <td>{r.decision && <span className={`dec ${r.decision}`}>{r.decision.replace('_', ' ')}</span>}</td>
                <td>{r.asset_id ? <Link to={`/assets/${r.asset_id}`}>{r.asset_title?.slice(0, 50)}</Link> : '-'}</td>
                <td className="small muted">{typeof r.detail === 'string' ? r.detail : JSON.stringify(r.detail)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {data?.length === 0 && <p className="muted">No activity yet.</p>}
      </div>
    </div>
  )
}

interface LabelDef { code: string; name: string; category: string; colour: string; description: string }

export function About() {
  const { data } = useApi<LabelDef[]>('/labels')
  const cats: [string, string][] = [
    ['provenance', 'Provenance: who this knowledge comes from'],
    ['protocol', 'Protocol: how it should be treated'],
    ['permission', 'Permission: what use is welcome'],
  ]
  return (
    <div className="grid" style={{ maxWidth: 940 }}>
      <h1>About TK Labels and this project</h1>
      <section className="card">
        <p>
          <strong>Traditional Knowledge (TK) Labels</strong> are a tool created by <a href="https://localcontexts.org" target="_blank" rel="noopener noreferrer">Local Contexts</a> so
          that Indigenous communities can add cultural protocols to records held by archives and museums, in the community's own terms.
          This project turns those Labels into <em>enforceable</em> access rules inside a repository, and lets the custodian community decide how each Label behaves.
        </p>
        <p className="small muted">The Label names and meanings below follow the Local Contexts taxonomy; descriptions here are shortened paraphrases. The badge graphics are this project's own, not the official icons.</p>
      </section>
      {cats.map(([cat, title]) => (
        <section key={cat}>
          <h2>{title}</h2>
          <div className="grid cols-2">
            {data?.filter((l) => l.category === cat).map((l) => (
              <div className="card" key={l.code}>
                <LabelBadge label={{ ...l, category: l.category }} />
                <p className="small" style={{ margin: '8px 0 0' }}>{l.description}</p>
              </div>
            ))}
          </div>
        </section>
      ))}
      <section className="card">
        <h2>Where the data comes from</h2>
        <ul>
          <li><strong>Narratives and research:</strong> publications digitised from the Ministry of Tribal Affairs portal and Tribal Research Institutes (Internet Archive collection "IndiaTribal"). Catalogue metadata only; no licence is stated.</li>
          <li><strong>Oral histories, performances and material-culture documentation:</strong> audio and video field recordings from IGRMS (Bhopal), IGNCA and the Indian Culture portal (Internet Archive items "dni.ncaa.*"), mostly CC BY-NC 4.0.</li>
          <li><strong>Community register:</strong> a curated seed list of Scheduled Tribe communities, used to route records to a custodian. It is not an official list.</li>
        </ul>
        <h3>What is real and what is a demonstration</h3>
        <ul>
          <li>Real: the catalogue records (titles, places, descriptions, languages, licences, source links).</li>
          <li><strong>Demonstration only:</strong> which community "owns" a record (keyword matching), every TK Label marked "demo seed", every rule, and every person. No community has endorsed any of it.</li>
          <li>The original media remain publicly hosted by the Internet Archive. This prototype hides the link unless the community's rules allow it. A real deployment must store the media itself so protocols cannot be bypassed.</li>
        </ul>
      </section>
    </div>
  )
}
