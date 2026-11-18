import { Link, useParams } from 'react-router-dom'
import { TYPE_OPTIONS } from '../api'
import { ErrorBox, Loading } from '../components'
import { useApi } from '../hooks'

interface Comm {
  id: number
  name: string
  states: string
  pvtg: boolean
  description: string
  assets: number
  has_steward: boolean
}

export function Communities() {
  const { data, error, loading } = useApi<Comm[]>('/communities')
  return (
    <div>
      <h1>Communities</h1>
      <p className="muted">
        The register is a curated seed list of Scheduled Tribe communities whose names appear in the records. Verify
        against the Ministry of Tribal Affairs' official ST lists before relying on it. A community with a demo steward can govern its records.
      </p>
      <ErrorBox msg={error} />
      {loading && <Loading />}
      <div className="grid cols-3">
        {data?.map((c) => (
          <Link key={c.id} to={`/communities/${c.id}`} className="card link">
            <h3>{c.name}</h3>
            <div className="meta"><span>{c.states}</span></div>
            <div className="chips" style={{ marginTop: 6 }}>
              <span className="chip">{c.assets} records</span>
              {c.pvtg && <span className="chip">PVTG</span>}
              {c.has_steward && <span className="chip">demo steward</span>}
            </div>
          </Link>
        ))}
      </div>
    </div>
  )
}

interface Detail {
  id: number
  name: string
  states: string
  pvtg: boolean
  description: string
  by_type: Record<string, number>
  labels: { name: string; count: number }[]
  pending_requests: number
}

export function CommunityPage() {
  const { id } = useParams()
  const { data: c, error, loading } = useApi<Detail>(`/communities/${id}`)
  if (loading && !c) return <Loading />
  if (error || !c) return <ErrorBox msg={error ?? 'Not found'} />
  const total = Object.values(c.by_type).reduce((a, b) => a + b, 0)
  return (
    <div className="grid">
      <div>
        <h1>{c.name}</h1>
        <p>{c.description}</p>
        <p className="muted small">States: {c.states}</p>
        <Link className="btn primary" to={`/browse?community=${c.id}`}>Browse {total} records</Link>
      </div>
      <div className="grid cols-2">
        <section className="card">
          <h3>Records by kind</h3>
          {TYPE_OPTIONS.map(([k, l]) => (
            <div key={k} className="row between small"><span>{l}</span><strong>{c.by_type[k] ?? 0}</strong></div>
          ))}
        </section>
        <section className="card">
          <h3>Labels this community uses</h3>
          {c.labels.length === 0 && <p className="muted small">No labels yet.</p>}
          {c.labels.map((l) => (
            <div key={l.name} className="row between small"><span>{l.name}</span><strong>{l.count}</strong></div>
          ))}
        </section>
      </div>
    </div>
  )
}
