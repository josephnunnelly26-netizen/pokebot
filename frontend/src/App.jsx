import { useEffect, useRef, useState } from 'react'
import { get, post } from './api'
import { startAlertPolling, unlockSound, askPermission } from './alerts'
import Overview from './pages/Overview'
import Products from './pages/Products'
import Retailers from './pages/Retailers'
import Purchases from './pages/Purchases'
import History from './pages/History'
import Settings from './pages/Settings'
import Login from './pages/Login'

const PAGES = [
  { id: 'overview', label: 'Overview', ico: '◉', C: Overview },
  { id: 'products', label: 'Products', ico: '▦', C: Products },
  { id: 'purchases', label: 'Purchases', ico: '🛒', C: Purchases },
  { id: 'retailers', label: 'Stores', ico: '🏬', C: Retailers },
  { id: 'history', label: 'History', ico: '🕘', C: History },
  { id: 'settings', label: 'Settings', ico: '⚙', C: Settings },
]

function useHash() {
  const read = () => (window.location.hash.replace(/^#\/?/, '').split('?')[0] || 'overview')
  const [h, setH] = useState(read)
  useEffect(() => {
    const f = () => setH(read())
    window.addEventListener('hashchange', f)
    return () => window.removeEventListener('hashchange', f)
  }, [])
  return h
}

export default function App() {
  const [user, setUser] = useState(undefined)
  const page = useHash()

  useEffect(() => {
    get('/auth/me').then(setUser).catch(() => setUser(null))
    const out = () => setUser(null)
    window.addEventListener('pb-logout', out)
    return () => window.removeEventListener('pb-logout', out)
  }, [])

  if (user === undefined) return <div className="login muted">Loading…</div>
  if (!user) return <Login onLogin={setUser} />
  return <Shell page={page} user={user} onLogout={() => post('/auth/logout').finally(() => setUser(null))} />
}

function Shell({ page, user, onLogout }) {
  const [toasts, setToasts] = useState([])
  const [pending, setPending] = useState(0)
  const prefs = useRef({ enabled: true, sound: true, autoOpen: true })
  const current = PAGES.find(p => p.id === page) || PAGES[0]

  useEffect(() => {
    get('/settings').then(s => { prefs.current = { ...prefs.current, ...s.notifications.browser } }).catch(() => {})
    const unlock = () => { unlockSound(); window.removeEventListener('pointerdown', unlock) }
    window.addEventListener('pointerdown', unlock)
    if ('Notification' in window && Notification.permission === 'granted') askPermission()
    const stop = startAlertPolling({
      getPrefs: () => prefs.current,
      onAlert: n => {
        setToasts(t => [...t.slice(-3), n])
        setTimeout(() => setToasts(t => t.filter(x => x.id !== n.id)), 12000)
        if (n.event === 'approval_needed') setPending(p => p + 1)
      },
    })
    return stop
  }, [])

  useEffect(() => {
    const load = () => get('/purchase-requests?status=pending').then(r => setPending(r.length)).catch(() => {})
    load()
    const t = setInterval(load, 20000)
    return () => clearInterval(t)
  }, [page])

  const C = current.C
  return (
    <div className="shell">
      <aside className="side">
        <div className="brand"><img src="/icon.svg" alt="" /> Restock Monitor</div>
        <nav className="nav">
          {PAGES.map(p => (
            <a key={p.id} href={'#/' + p.id} className={p.id === current.id ? 'active' : ''}>
              <span>{p.ico}</span>{p.label}
              {p.id === 'purchases' && pending > 0 && <span className="badge orange">{pending}</span>}
            </a>
          ))}
        </nav>
        <div className="spacer" />
        <div className="muted small" style={{ padding: '0 12px 8px' }}>Signed in as {user.username}</div>
        <button className="btn-sm" style={{ margin: '0 8px' }} onClick={onLogout}>Log out</button>
      </aside>
      <main className="main">
        <C onLogout={onLogout} prefs={prefs} />
      </main>
      <nav className="bottom-nav">
        {PAGES.map(p => (
          <a key={p.id} href={'#/' + p.id} className={p.id === current.id ? 'active' : ''}>
            <span className="ico">{p.ico}</span>{p.label}
            {p.id === 'purchases' && pending > 0 && <span className="dot" />}
          </a>
        ))}
      </nav>
      <div className="toasts">
        {toasts.map(n => (
          <div key={n.id} className={'toast ' + n.event} onClick={() => setToasts(t => t.filter(x => x.id !== n.id))}>
            <div style={{ fontWeight: 700 }}>{n.title}</div>
            <div className="small muted">{n.message}{n.price != null && ` · $${n.price.toFixed(2)}`}</div>
            {n.url && <a className="small" href={n.url} target="_blank" rel="noopener noreferrer">Open link →</a>}
          </div>
        ))}
      </div>
    </div>
  )
}
