import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import type { Asset } from '../api'
import { AssetCard, ErrorBox, Loading } from '../components'
import { useApi } from '../hooks'
import { useAuth } from '../auth'

interface Facets {
  types: { value: string; label: string; count: number }[]
  states: { value: string; count: number }[]
  media: { value: string; count: number }[]
  communities: { id: number; name: string; count: number }[]
  unassigned: number
  labels: { code: string; name: string; category: string; count: number }[]
}
interface Page {
  items: Asset[]
  total: number
  page: number
  page_size: number
}

function FacetList({
  title,
  items,
  current,
  onPick,
}: {
  title: string
  items: { key: string; label: string; count: number }[]
  current: string
  onPick: (key: string) => void
}) {
  return (
    <>
      <h3>{title}</h3>
      <ul>
        {items.map((i) => (
          <li key={i.key}>
            <button className={current === i.key ? 'on' : ''} onClick={() => onPick(current === i.key ? '' : i.key)} aria-pressed={current === i.key}>
              <span>{i.label}</span>
              <span>{i.count}</span>
            </button>
          </li>
        ))}
      </ul>
    </>
  )
}

export default function Browse() {
  const [sp, setSp] = useSearchParams()
  const { user } = useAuth()
  const get = (k: string) => sp.get(k) ?? ''
  const [q, setQ] = useState(get('q'))
  // On phones the filter list starts collapsed so results are visible straight away.
  const [showFilters, setShowFilters] = useState(() => window.innerWidth > 860)
  useEffect(() => setQ(get('q')), [sp]) // eslint-disable-line react-hooks/exhaustive-deps

  const set = (patch: Record<string, string>) => {
    const next = new URLSearchParams(sp)
    Object.entries(patch).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)))
    if (!('page' in patch)) next.delete('page')
    setSp(next)
  }

  const facets = useApi<Facets>('/facets')
  const qs = new URLSearchParams()
  for (const k of ['q', 'type', 'community', 'state', 'label', 'media', 'sort', 'page']) if (get(k)) qs.set(k, get(k))
  const res = useApi<Page>(`/assets?${qs.toString()}`, [user?.id])
  const f = facets.data
  const page = Number(get('page') || 1)
  const pages = res.data ? Math.max(1, Math.ceil(res.data.total / res.data.page_size)) : 1
  const active = ['type', 'community', 'state', 'label', 'media'].filter((k) => get(k))

  return (
    <div className="browse">
      <aside className="card facets" aria-label="Filters">
        <button className="ghost filter-toggle" aria-expanded={showFilters} onClick={() => setShowFilters(!showFilters)}>
          {showFilters ? 'Hide filters' : `Filters${active.length ? ` (${active.length})` : ''}`}
        </button>
        {showFilters && f ? (
          <>
            <FacetList title="Kind of heritage" current={get('type')} onPick={(v) => set({ type: v })}
              items={f.types.map((t) => ({ key: t.value, label: t.label, count: t.count }))} />
            <FacetList title="Format" current={get('media')} onPick={(v) => set({ media: v })}
              items={f.media.map((t) => ({ key: t.value, label: t.value, count: t.count }))} />
            <FacetList title="Community" current={get('community')} onPick={(v) => set({ community: v })}
              items={[{ key: 'unassigned', label: 'Awaiting community claim', count: f.unassigned },
                ...f.communities.map((c) => ({ key: String(c.id), label: c.name, count: c.count }))]} />
            <FacetList title="State / UT" current={get('state')} onPick={(v) => set({ state: v })}
              items={f.states.map((s) => ({ key: s.value, label: s.value, count: s.count }))} />
            <FacetList title="TK Label" current={get('label')} onPick={(v) => set({ label: v })}
              items={f.labels.filter((l) => l.count > 0).map((l) => ({ key: l.code, label: l.name, count: l.count }))} />
          </>
        ) : showFilters ? (
          <Loading what="Loading filters" />
        ) : null}
      </aside>

      <section>
        <h1>Browse the archive</h1>
        <form
          className="row"
          role="search"
          onSubmit={(e) => {
            e.preventDefault()
            set({ q: q.trim() })
          }}
        >
          <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search titles, keywords, communities, states…" aria-label="Search" style={{ flex: 1, minWidth: 220 }} />
          <button className="primary" type="submit">Search</button>
          <select aria-label="Sort" value={get('sort') || 'title'} onChange={(e) => set({ sort: e.target.value })} style={{ width: 'auto' }}>
            <option value="title">A – Z</option>
            <option value="newest">Newest first</option>
            <option value="oldest">Oldest first</option>
          </select>
        </form>
        <div className="row" style={{ margin: '10px 0' }}>
          <span className="muted small">{res.data ? `${res.data.total.toLocaleString()} records` : ''}</span>
          {(active.length > 0 || get('q')) && (
            <button className="ghost small" onClick={() => setSp(new URLSearchParams())}>Clear all filters</button>
          )}
          {!user && <span className="muted small">Browsing as a public visitor. Log in to see what your role allows.</span>}
        </div>
        <ErrorBox msg={res.error} />
        {res.loading && !res.data && <Loading />}
        <div className="grid cols-2" style={{ opacity: res.loading ? 0.6 : 1 }}>
          {res.data?.items.map((a) => <AssetCard key={a.id} a={a} />)}
        </div>
        {res.data && res.data.items.length === 0 && <p className="card">No records match these filters.</p>}
        {pages > 1 && (
          <nav className="pager" aria-label="Pagination">
            <button disabled={page <= 1} onClick={() => set({ page: String(page - 1) })}>← Previous</button>
            <span className="muted small">Page {page} of {pages}</span>
            <button disabled={page >= pages} onClick={() => set({ page: String(page + 1) })}>Next →</button>
          </nav>
        )}
      </section>
    </div>
  )
}
