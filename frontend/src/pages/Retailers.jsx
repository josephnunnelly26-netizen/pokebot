import { useState } from 'react'
import { get, post, put } from '../api'
import { Badge, Field, Modal, Toggle, useData } from '../ui'
import { ago } from '../util'

const STATUS = {
  ok: ['Connected', 'green'], idle: ['Waiting', 'blue'], error: ['Errors', 'red'], blocked: ['Paused by store', 'orange'],
  disabled: ['Disabled', ''], needs_setup: ['Needs API key', 'orange'], manual: ['Manual watch', 'purple'],
}
const METHOD = { official_api: ['Official API', 'green'], page_check: ['Polite page check', 'orange'], manual: ['Manual + links', 'purple'], simulated: ['Practice', 'blue'] }

export default function Retailers() {
  const [rows, reload] = useData(() => get('/retailers'), [], 15000)
  const [editing, setEditing] = useState(null)
  const toggle = async (r, enabled) => {
    if (enabled && r.method === 'page_check' && !r.optional_page_check && !confirm(`${r.name}: ${r.terms_note}\n\nOnly enable page checks if the store's terms allow it. Enable?`)) return
    await put(`/retailers/${r.key}`, { enabled }); reload()
  }
  return (
    <div className="grid">
      <div className="topbar"><h1 className="grow">Stores</h1></div>
      <p className="muted" style={{ margin: 0 }}>Each store has its own module. Official APIs are the most reliable. Stores without one are "manual watch": the app keeps your list, budget and one-tap links, but doesn't read their site.</p>
      {!rows && <div className="muted">Loading…</div>}
      <div className="grid" style={{ gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))' }}>
        {rows?.map(r => {
          const [st, sc] = STATUS[r.status] || [r.status, '']
          const [m, mc] = METHOD[r.method] || [r.method, '']
          return (
            <div className="card grid" key={r.key} style={{ gap: 10, alignContent: 'start' }}>
              <div className="row" style={{ justifyContent: 'space-between' }}>
                <h2 style={{ margin: 0 }}>{r.name}</h2>
                <Toggle checked={r.enabled} onChange={v => toggle(r, v)} />
              </div>
              <div className="row"><Badge color={sc}>{st}</Badge>{!r.manual && <Badge color={mc}>{m}</Badge>}{r.supports_cart_link && <Badge>Cart links</Badge>}{r.supports_checkout && <Badge color="green">Checkout</Badge>}</div>
              <div className="small muted">{r.description}</div>
              <div className="grid small" style={{ gridTemplateColumns: '1fr 1fr', gap: 6 }}>
                <div><span className="muted">Products:</span> {r.products}</div>
                <div><span className="muted">Errors:</span> {r.error_count}</div>
                <div><span className="muted">Last success:</span> {ago(r.last_success_at)}</div>
                <div><span className="muted">Request gap:</span> {r.request_gap_seconds}s</div>
              </div>
              {r.status === 'blocked' && r.cooldown_until && <div className="small" style={{ color: '#fcd34d' }}>Store refused checks. Resuming {ago(r.cooldown_until)}.</div>}
              {r.last_error && r.status !== 'ok' && <div className="small" style={{ color: '#fca5a5' }}>{r.last_error}</div>}
              {r.terms_note && <div className="small muted">ℹ {r.terms_note}</div>}
              <div className="row"><button className="btn-sm" onClick={() => setEditing(r)}>Settings{r.credential_fields.length ? ' & API key' : ''}</button></div>
            </div>
          )
        })}
      </div>
      {editing && <RetailerForm r={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload() }} />}
    </div>
  )
}

function RetailerForm({ r, onClose, onSaved }) {
  const [creds, setCreds] = useState({ ...r.credentials })
  const [allowPC, setAllowPC] = useState(r.page_checks_allowed)
  const [gap, setGap] = useState(r.request_gap_seconds)
  const [minI, setMinI] = useState(r.min_interval_seconds)
  const [test, setTest] = useState({ sku: '', url: '' })
  const [result, setResult] = useState(null)
  const [err, setErr] = useState('')
  const save = async () => {
    try { await put(`/retailers/${r.key}`, { credentials: creds, request_gap_seconds: Number(gap), min_interval_seconds: Number(minI), ...(r.optional_page_check ? { page_checks_allowed: allowPC } : {}) }); onSaved() }
    catch (e) { setErr(e.message) }
  }
  const runTest = async () => {
    setResult({ message: 'Testing…' })
    try {
      await put(`/retailers/${r.key}`, { credentials: creds })
      setResult(await post(`/retailers/${r.key}/test`, test))
    } catch (e) { setResult({ ok: false, message: e.message }) }
  }
  return (
    <Modal title={`${r.name} settings`} onClose={onClose}>
      <div className="grid">
        {r.credential_fields.map(f => (
          <Field key={f.name} label={f.label} hint={f.help}>
            {f.multiline
              ? <textarea value={creds[f.name] || ''} onChange={e => setCreds({ ...creds, [f.name]: e.target.value })} placeholder="-----BEGIN PRIVATE KEY-----" />
              : <input type={f.secret ? 'password' : 'text'} autoComplete="off" value={creds[f.name] || ''} onChange={e => setCreds({ ...creds, [f.name]: e.target.value })} />}
          </Field>
        ))}
        {r.credential_fields.length > 0 && <div className="small muted">🔒 Keys are encrypted in the database and never shown again in full.</div>}
        {r.optional_page_check && (
          <div className="card grid" style={{ background: 'var(--panel-2)' }}>
            <Toggle checked={allowPC} onChange={v => setAllowPC(v)} label="Allow polite page checks" />
            <div className="small muted">{r.name} has no official stock API. Turn this on only if you've read the store's terms and they allow automated checks. The app reads public product data, obeys robots.txt, waits {r.request_gap_seconds}s between requests, and stops for hours if the store refuses. It never bypasses bot checks, CAPTCHAs or waiting rooms.</div>
            <div className="small" style={{ color: '#fcd34d' }}>ℹ {r.terms_note}</div>
          </div>
        )}
        <div className="form-grid">
          <Field label="Seconds between requests" hint="Politeness / rate limit for this store."><input type="number" step="0.1" min="0.2" value={gap} onChange={e => setGap(e.target.value)} /></Field>
          <Field label="Minimum check interval (s)" hint="No product here is checked more often."><input type="number" min="5" value={minI} onChange={e => setMinI(e.target.value)} /></Field>
        </div>
        {r.method !== 'manual' && (!r.optional_page_check || allowPC) && (
          <div className="card grid" style={{ background: 'var(--panel-2)' }}>
            <h3>Test connection</h3>
            <div className="form-grid">
              <Field label="SKU / item ID"><input value={test.sku} onChange={e => setTest({ ...test, sku: e.target.value })} /></Field>
              <Field label="or product link"><input value={test.url} onChange={e => setTest({ ...test, url: e.target.value })} /></Field>
            </div>
            <div><button className="btn-sm" onClick={runTest}>Run test</button></div>
            {result && <div className={'banner ' + (result.ok ? 'blue' : result.ok === false ? 'red' : '')} style={{ margin: 0 }}>
              {result.message}{result.result && <> · {result.result.title} · {result.result.status} · ${result.result.price}</>}
            </div>}
          </div>
        )}
        {err && <div className="banner red">{err}</div>}
        <div className="row end"><button onClick={onClose}>Cancel</button><button className="btn-primary" onClick={save}>Save</button></div>
      </div>
    </Modal>
  )
}
