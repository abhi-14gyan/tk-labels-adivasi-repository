import { Link } from 'react-router-dom'
import { TYPE_OPTIONS } from '../api'
import { ErrorBox, Loading } from '../components'
import { useApi } from '../hooks'

interface Stats {
  assets: number
  assigned: number
  unassigned: number
  communities: number
  labels_applied: number
  by_type: Record<string, number>
}

export default function Home() {
  const { data: s, error, loading } = useApi<Stats>('/stats')
  return (
    <div>
      <section className="hero">
        <h1>Adivasi Heritage Repository</h1>
        <p>
          A digital archive where tribal communities - not the institution holding the files - decide who may see, hear,
          download and re-use their narratives, oral histories and cultural material, using Traditional Knowledge (TK) Labels.
        </p>
        <div className="row">
          <Link className="btn primary" style={{ background: 'var(--accent)', borderColor: 'var(--accent)', color: '#241a05' }} to="/browse">Browse the archive</Link>
          <Link className="btn" style={{ color: 'inherit', borderColor: 'rgba(255,255,255,.5)' }} to="/login">Try a demo persona</Link>
        </div>
      </section>

      <ErrorBox msg={error} />
      {loading && !s && <Loading />}
      {s && (
        <div className="grid cols-3">
          <div className="card stat"><b>{s.assets.toLocaleString()}</b>real catalogue records</div>
          <div className="card stat"><b>{s.communities}</b>communities in the register</div>
          <div className="card stat"><b>{s.assigned.toLocaleString()}</b>records with a custodian community ({s.unassigned.toLocaleString()} awaiting claim)</div>
          <div className="card stat"><b>{s.labels_applied.toLocaleString()}</b>illustrative TK Labels applied</div>
        </div>
      )}

      {s && (
        <>
          <div className="spacer" />
          <h2>Four kinds of heritage</h2>
          <div className="grid cols-2">
            {TYPE_OPTIONS.map(([key, label]) => (
              <Link key={key} to={`/browse?type=${key}`} className="card link">
                <h3>{label}</h3>
                <p className="muted small" style={{ margin: 0 }}>{(s.by_type[key] ?? 0).toLocaleString()} records</p>
              </Link>
            ))}
          </div>
        </>
      )}

      <div className="spacer" />
      <div className="grid cols-2">
        <section className="card">
          <h2>How access works</h2>
          <ol>
            <li>Each record has a <strong>custodian community</strong> (or is "awaiting claim" and restricted).</li>
            <li>The community's steward attaches <strong>TK Labels</strong> that say how the material should be treated.</li>
            <li>The steward writes <strong>rules</strong>: who, for what purpose, in which season, and for which action.</li>
            <li>For every request the repository explains <strong>why</strong> it said yes, no, or "ask first".</li>
            <li>Everything is written to an <strong>audit log</strong> the community can read.</li>
          </ol>
        </section>
        <section className="card">
          <h2>About the data</h2>
          <p className="small">
            The records are <strong>real catalogue metadata</strong> from the Internet Archive: Ministry of Tribal Affairs
            / Tribal Research Institute publications and IGRMS, IGNCA and Indian Culture portal field recordings.
          </p>
          <p className="small">
            Those sources contain <strong>no</strong> information about what any community wants. The labels, rules and
            people in this demo are <strong>illustrative</strong> so the access model can be shown. See{' '}
            <Link to="/about">About TK Labels</Link>.
          </p>
        </section>
      </div>
    </div>
  )
}
