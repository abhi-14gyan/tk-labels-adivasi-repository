import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import type { User } from '../api'
import { useAuth } from '../auth'
import { ErrorBox, Loading } from '../components'
import { useApi } from '../hooks'

export default function Login() {
  const { login } = useAuth()
  const nav = useNavigate()
  const demo = useApi<{ password: string; users: User[] }>('/auth/demo-users')
  const [username, setU] = useState('')
  const [password, setP] = useState('')
  const [err, setErr] = useState<string | null>(null)

  const go = async (u: string, p: string) => {
    setErr(null)
    try {
      await login(u, p)
      nav('/')
    } catch (e) {
      setErr((e as Error).message)
    }
  }
  const groups: [string, User[]][] = demo.data
    ? [
        ['Repository', demo.data.users.filter((u) => u.role === 'admin' || u.role === 'researcher')],
        ['Community stewards (decide rules and labels)', demo.data.users.filter((u) => u.role === 'steward')],
        ['Community members (gender and initiation affect TK protocols)', demo.data.users.filter((u) => u.role === 'member')],
      ]
    : []

  return (
    <div className="grid" style={{ maxWidth: 980 }}>
      <h1>Log in</h1>
      <p className="muted">
        This is a demonstration. The people below are <strong>fictional personas</strong> created to show how the same
        record is treated differently for different people. Open one restricted record as several personas to see it.
      </p>
      <form className="card" onSubmit={(e) => { e.preventDefault(); go(username, password) }} style={{ maxWidth: 420 }}>
        <label className="f" htmlFor="u">Username</label>
        <input id="u" type="text" value={username} onChange={(e) => setU(e.target.value)} autoComplete="username" required />
        <label className="f" htmlFor="p">Password</label>
        <input id="p" type="password" value={password} onChange={(e) => setP(e.target.value)} autoComplete="current-password" required />
        <ErrorBox msg={err} />
        <div className="spacer" />
        <button className="primary">Log in</button>
      </form>
      {demo.loading && <Loading />}
      {groups.map(([title, users]) => (
        <section key={title}>
          <h3>{title}</h3>
          <div className="demo-users">
            {users.map((u) => (
              <button key={u.id} onClick={() => go(u.username, demo.data!.password)}>
                <strong>{u.display_name}</strong>
                <div className="small muted">
                  {u.username}
                  {u.gender ? ` · ${u.gender}` : ''}
                  {u.role === 'member' || u.role === 'steward' ? (u.initiated ? ' · initiated' : ' · not initiated') : ''}
                </div>
                <div className="small muted">{u.blurb}</div>
              </button>
            ))}
          </div>
        </section>
      ))}
      {demo.data && <p className="small muted">Demo password for every persona: <code>{demo.data.password}</code></p>}
    </div>
  )
}
