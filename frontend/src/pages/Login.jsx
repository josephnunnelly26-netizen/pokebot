import { useState } from 'react'
import { post } from '../api'
import { Field } from '../ui'

export default function Login({ onLogin }) {
  const [username, setU] = useState('')
  const [password, setP] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async e => {
    e.preventDefault()
    setBusy(true); setErr('')
    try {
      const r = await post('/auth/login', { username, password })
      onLogin({ username: r.username })
    } catch (ex) { setErr(ex.message) } finally { setBusy(false) }
  }
  return (
    <div className="login">
      <form className="card grid" onSubmit={submit}>
        <div className="brand" style={{ padding: 0 }}><img src="/icon.svg" alt="" width="32" /> <h1>Restock Monitor</h1></div>
        <Field label="Username"><input autoComplete="username" value={username} onChange={e => setU(e.target.value)} autoFocus /></Field>
        <Field label="Password"><input type="password" autoComplete="current-password" value={password} onChange={e => setP(e.target.value)} /></Field>
        {err && <div className="banner red" style={{ margin: 0 }}>{err}</div>}
        <button className="btn-primary btn-big" disabled={busy || !username || !password}>{busy ? 'Signing in…' : 'Sign in'}</button>
      </form>
    </div>
  )
}
