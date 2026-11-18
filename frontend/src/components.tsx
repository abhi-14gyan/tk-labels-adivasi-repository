import { Link } from 'react-router-dom'
import { ACTION_LABELS, DECISION_TEXT, MONTHS, type Access, type Action, type Asset, type Decision, type Label } from './api'

const ICON: Record<Decision, string> = { allow: '✓', require_approval: '◔', deny: '⊘' }

export function DecisionBadge({ d }: { d: Decision }) {
  return (
    <span className={`dec ${d}`}>
      <span aria-hidden>{ICON[d]}</span> {DECISION_TEXT[d]}
    </span>
  )
}

/** Simple geometric badge. NOT the official Local Contexts icon set. */
export function LabelBadge({ label, title }: { label: Pick<Label, 'name' | 'colour' | 'category' | 'code'>; title?: string }) {
  const shape =
    label.category === 'provenance' ? (
      <circle cx="6" cy="6" r="5" fill="none" stroke="#fff" strokeWidth="1.6" />
    ) : label.category === 'protocol' ? (
      <path d="M6 1 11 6 6 11 1 6Z" fill="none" stroke="#fff" strokeWidth="1.6" />
    ) : (
      <rect x="1.5" y="1.5" width="9" height="9" rx="1.5" fill="none" stroke="#fff" strokeWidth="1.6" />
    )
  return (
    <span className="tkbadge" style={{ background: label.colour }} title={title ?? label.name}>
      <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden>
        {shape}
      </svg>
      {label.name}
    </span>
  )
}

export function seasonText(months?: number[]): string {
  if (!months || !months.length) return ''
  return [...months].sort((a, b) => a - b).map((m) => MONTHS[m - 1]).join(', ')
}

export function AssetCard({ a }: { a: Asset }) {
  const restricted = a.view_media && a.view_media !== 'allow'
  return (
    <article className="card asset">
      <div className="row between">
        <span className="chip">{a.asset_type_label}</span>
        {a.view_media && <DecisionBadge d={a.view_media} />}
      </div>
      <h3>
        <Link to={`/assets/${a.id}`}>{a.title}</Link>
      </h3>
      <div className="meta">
        <span>{a.community ? a.community.name : 'Awaiting community claim'}</span>
        {a.state && <span>{a.state}</span>}
        {a.year && <span>{a.year}</span>}
        <span>{a.media_type}</span>
      </div>
      {a.description && <p className="small muted" style={{ margin: 0 }}>{a.description}</p>}
      <div className="chips">
        {a.labels.slice(0, 5).map((l) => (
          <LabelBadge key={l.code} label={l} />
        ))}
        {a.labels.length > 5 && <span className="chip">+{a.labels.length - 5}</span>}
      </div>
      {restricted && <span className="small muted">Access is governed by the community's protocols.</span>}
    </article>
  )
}

const ORDER: Action[] = ['view_metadata', 'view_media', 'download', 'reuse']

/** The "why can / can't I..." panel: every decision with its human-readable reasons. */
export function AccessPanel({ access }: { access: Access }) {
  return (
    <div>
      {ORDER.map((act) => {
        const d = access.decisions[act]
        return (
          <div className="access-row" key={act}>
            <div className="row between">
              <strong>{ACTION_LABELS[act]}</strong>
              <DecisionBadge d={d.decision} />
            </div>
            <ul className="why">
              {d.reasons.map((r, i) => (
                <li key={i}>{r}</li>
              ))}
            </ul>
          </div>
        )
      })}
      {access.advisories.map((n, i) => (
        <div className="notice" key={i}>
          {n}
        </div>
      ))}
    </div>
  )
}

export function Loading({ what = 'Loading' }: { what?: string }) {
  return (
    <p className="muted" role="status">
      {what}…
    </p>
  )
}
export function ErrorBox({ msg }: { msg: string | null }) {
  return msg ? (
    <div className="err" role="alert">
      {msg}
    </div>
  ) : null
}
