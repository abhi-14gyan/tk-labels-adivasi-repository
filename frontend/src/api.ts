export type Decision = 'allow' | 'require_approval' | 'deny'
export type Action = 'view_metadata' | 'view_media' | 'download' | 'reuse'
export type Purpose = 'research' | 'education' | 'community' | 'commercial'

export interface Label {
  id: number
  code: string
  name: string
  category: string
  colour: string
  restrictive: boolean
  description: string
  custom_text: string
  params: { months?: number[] }
  source: string
  applied_by: string
}

export interface ActionDecision {
  action: Action
  decision: Decision
  reasons: string[]
  matched_rules: { id: number; name: string; effect: string }[]
}

export interface Access {
  decisions: Record<Action, ActionDecision>
  advisories: string[]
  redactions: string[]
}

export interface Asset {
  id: number
  title: string
  asset_type: string
  asset_type_label: string
  media_type: string
  institution: string
  creators: string
  year: number | null
  language: string
  state: string
  licence: string
  extent: string
  community: { id: number; name: string } | null
  labels: Label[]
  keywords: string[]
  description: string
  view_media?: Decision
  place?: string
  redacted?: string[]
  access?: Access
  also_communities?: string[]
  can_manage?: boolean
  my_requests?: { id: number; action: string; status: string; steward_note: string }[]
}

export interface User {
  id: number
  username: string
  display_name: string
  role: 'admin' | 'steward' | 'member' | 'researcher'
  community_id: number | null
  community: string | null
  gender: string | null
  initiated: boolean
  blurb: string
}

export interface Rule {
  id: number
  community_id: number
  name: string
  scope_type: string
  scope_value: string
  actions: Action[]
  effect: Decision
  conditions: {
    roles?: string[]
    membership?: string
    gender?: string
    initiated?: boolean
    purposes?: string[]
    months?: number[]
  }
  priority: number
  active: boolean
  override_labels: boolean
  note: string
  created_by: string
}

export interface AccessRequest {
  id: number
  asset: { id: number; title: string }
  requester: { username: string; name: string; role: string }
  action: string
  purpose: string
  justification: string
  status: 'pending' | 'approved' | 'rejected'
  steward_note: string
  decided_by: string
  created_at: string
  decided_at: string | null
}

const TOKEN_KEY = 'tk.token'

export const getToken = (): string | null => {
  try {
    return localStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}
export const setToken = (t: string | null) => {
  try {
    if (t) localStorage.setItem(TOKEN_KEY, t)
    else localStorage.removeItem(TOKEN_KEY)
  } catch {
    /* storage unavailable: session-only */
  }
}

export class ApiError extends Error {
  status: number
  detail: unknown
  constructor(status: number, message: string, detail: unknown) {
    super(message)
    this.status = status
    this.detail = detail
  }
}

export async function api<T>(path: string, opts: { method?: string; body?: unknown } = {}): Promise<T> {
  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  if (opts.body !== undefined) headers['Content-Type'] = 'application/json'
  const res = await fetch(`/api${path}`, {
    method: opts.method ?? (opts.body !== undefined ? 'POST' : 'GET'),
    headers,
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
  })
  const text = await res.text()
  const data = text ? JSON.parse(text) : null
  if (!res.ok) {
    const d = data?.detail
    const msg =
      typeof d === 'string'
        ? d
        : Array.isArray(d)
          ? d.map((x: { msg?: string }) => x.msg).join('; ')
          : d?.reasons?.join(' ') ?? res.statusText
    throw new ApiError(res.status, msg, d)
  }
  return data as T
}

export const ACTION_LABELS: Record<Action, string> = {
  view_metadata: 'See catalogue record',
  view_media: 'Open / listen / watch',
  download: 'Download',
  reuse: 'Re-use in new work',
}
export const PURPOSE_LABELS: Record<Purpose, string> = {
  research: 'Research',
  education: 'Education',
  community: 'Community use',
  commercial: 'Commercial',
}
export const DECISION_TEXT: Record<Decision, string> = {
  allow: 'Allowed',
  require_approval: 'Needs approval',
  deny: 'Not permitted',
}
export const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
export const TYPE_OPTIONS = [
  ['narrative', 'Narrative / story'],
  ['oral_history', 'Oral history & performance'],
  ['artifact', 'Artifact & material culture'],
  ['research', 'Research & documentation'],
] as const
