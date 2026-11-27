import { useEffect, useState } from 'react'
import { get, post, put } from '../api'
import { askPermission, beep, unlockSound } from '../alerts'
import { Field, Toggle } from '../ui'
import { label } from '../util'

export default function Settings({ prefs, onLogout }) {
  const [s, setS] = useState(null)
  const [msg, setMsg] = useState('')
  const [perm, setPerm] = useState('Notification' in window ? Notification.permission : 'unsupported')
  useEffect(() => { get('/settings').then(setS) }, [])
  if (!s) return <div className="muted">Loading…</div>

  const flash = m => { setMsg(m); setTimeout(() => setMsg(''), 5000) }
  const save = async patch => {
    try {
      const next = await put('/settings', patch)
      setS(next)
      prefs.current = { ...prefs.current, ...next.notifications.browser }
      flash('Saved ✓')
    } catch (e) { flash('⚠ ' + e.message) }
  }
  const setPath = (path, value) => {
    const copy = structuredClone(s)
    let node = copy
    path.slice(0, -1).forEach(k => { node = node[k] })
    node[path[path.length - 1]] = value
    setS(copy)
  }
  const n = s.notifications, b = s.budgets
  const num = v => (v === '' || v === null ? null : Number(v))

  return (
    <div className="grid">
      <div className="topbar"><h1 className="grow">Settings</h1></div>
      {msg && <div className="banner blue" style={{ position: 'sticky', top: 8, zIndex: 5 }}>{msg}</div>}

      <div className="card grid">
        <h2>Purchasing</h2>
        {s.emergency_stop && <div className="banner red" style={{ margin: 0 }}>⛔ Emergency stop is on. <button className="btn-sm" onClick={() => post('/system/clear-emergency-stop').then(setS)}>Clear it</button></div>}
        <Toggle checked={s.purchasing_enabled} disabled={s.emergency_stop} label="Global purchasing switch (allow automatic checkout where a store supports it)"
          onChange={v => (!v || confirm('Allow automatic purchases at stores with an approved checkout interface, within your limits?')) && save({ purchasing_enabled: v })} />
        <p className="small muted" style={{ margin: 0 }}>Off = nothing is ever bought automatically. Approvals and cart links still work. Of your stores, only the Demo store has a checkout interface; real stores use approval + cart links.</p>
        <div className="row"><button className="btn-danger" onClick={() => confirm('Stop all purchasing and cancel pending approvals?') && post('/system/emergency-stop').then(setS)}>⛔ Emergency stop</button></div>
        <div className="form-grid">
          <Field label="Approval window (minutes)" hint="How long an approval request stays open."><input type="number" min="1" value={s.approval_minutes} onChange={e => setPath(['approval_minutes'], e.target.value)} /></Field>
          <Field label="Sales tax estimate (%)"><input type="number" step="0.01" value={s.tax_rate_percent} onChange={e => setPath(['tax_rate_percent'], e.target.value)} /></Field>
          <Field label="Default shipping ($)"><input type="number" step="0.01" value={s.shipping.default} onChange={e => setPath(['shipping', 'default'], e.target.value)} /></Field>
          <Field label="Free shipping over ($)"><input type="number" step="0.01" value={s.shipping.free_over ?? ''} onChange={e => setPath(['shipping', 'free_over'], e.target.value)} /></Field>
        </div>
        <div><button className="btn-primary" onClick={() => save({ approval_minutes: Number(s.approval_minutes), tax_rate_percent: Number(s.tax_rate_percent), shipping: { default: Number(s.shipping.default), free_over: num(s.shipping.free_over) } })}>Save purchasing</button></div>
      </div>

      <div className="card grid">
        <h2>Budgets</h2>
        <p className="small muted" style={{ margin: 0 }}>Leave blank for no limit. Purchases that would go over are blocked. Days and weeks follow your time zone.</p>
        <div className="form-grid">
          {[['max_price_per_item', 'Max price per item ($)'], ['max_quantity_per_order', 'Max quantity per order'], ['daily', 'Daily budget ($)'], ['weekly', 'Weekly budget ($)'], ['monthly', 'Monthly budget ($)'], ['total', 'Total budget ($)'], ['alert_percent', 'Warn me at (% used)']].map(([k, l]) =>
            <Field key={k} label={l}><input type="number" step="0.01" value={b[k] ?? ''} onChange={e => setPath(['budgets', k], e.target.value)} /></Field>)}
        </div>
        <div><button className="btn-primary" onClick={() => save({ budgets: Object.fromEntries(Object.entries(b).map(([k, v]) => [k, num(v)])) })}>Save budgets</button></div>
      </div>

      <div className="card grid">
        <h2>Alerts</h2>
        <div className="card grid" style={{ background: 'var(--panel-2)' }}>
          <Toggle checked={n.discord.enabled} onChange={v => setPath(['notifications', 'discord', 'enabled'], v)} label="Discord" />
          <div className="form-grid">
            <Field label="Webhook URL" hint="Discord channel → Edit channel → Integrations → Webhooks → New webhook → Copy URL."><input type="password" autoComplete="off" value={n.discord.webhook_url} onChange={e => setPath(['notifications', 'discord', 'webhook_url'], e.target.value)} placeholder="https://discord.com/api/webhooks/…" /></Field>
            <Field label="Ping on restock (optional)" hint="@everyone, or <@your-user-id>, to force a phone push."><input value={n.discord.mention} onChange={e => setPath(['notifications', 'discord', 'mention'], e.target.value)} placeholder="@everyone" /></Field>
          </div>
        </div>
        <div className="card grid" style={{ background: 'var(--panel-2)' }}>
          <Toggle checked={n.telegram.enabled} onChange={v => setPath(['notifications', 'telegram', 'enabled'], v)} label="Telegram" />
          <div className="form-grid">
            <Field label="Bot token" hint="From @BotFather."><input type="password" autoComplete="off" value={n.telegram.bot_token} onChange={e => setPath(['notifications', 'telegram', 'bot_token'], e.target.value)} /></Field>
            <Field label="Chat ID" hint="Message @userinfobot to get yours."><input value={n.telegram.chat_id} onChange={e => setPath(['notifications', 'telegram', 'chat_id'], e.target.value)} /></Field>
          </div>
        </div>
        <div className="card grid" style={{ background: 'var(--panel-2)' }}>
          <Toggle checked={n.email.enabled} onChange={v => setPath(['notifications', 'email', 'enabled'], v)} label="Email" />
          <div className="form-grid">
            {[['host', 'SMTP server', 'smtp.gmail.com'], ['port', 'Port', '587'], ['username', 'Username', ''], ['password', 'Password / app password', ''], ['from_addr', 'From', ''], ['to_addr', 'Send to', '']].map(([k, l, ph]) =>
              <Field key={k} label={l}><input type={k === 'password' ? 'password' : 'text'} autoComplete="off" placeholder={ph} value={n.email[k] ?? ''} onChange={e => setPath(['notifications', 'email', k], e.target.value)} /></Field>)}
          </div>
        </div>
        <div className="card grid" style={{ background: 'var(--panel-2)' }}>
          <b>This device (while the dashboard is open)</b>
          <Toggle checked={n.browser.enabled} onChange={v => setPath(['notifications', 'browser', 'enabled'], v)} label="Pop-up notifications" />
          <Toggle checked={n.browser.sound} onChange={v => setPath(['notifications', 'browser', 'sound'], v)} label="Sound alerts" />
          <div className="row">
            <button className="btn-sm" onClick={async () => setPerm(await askPermission())}>Allow notifications on this device ({perm})</button>
            <button className="btn-sm" onClick={() => { unlockSound(); beep('restock') }}>🔊 Test sound</button>
          </div>
          <p className="small muted" style={{ margin: 0 }}>For alerts when the dashboard is closed, use Discord's phone app (turn on notifications for your alert channel).</p>
        </div>
        <h3>Send alerts for</h3>
        <div className="form-grid">
          {Object.keys(n.events).map(k => <Toggle key={k} checked={n.events[k]} onChange={v => setPath(['notifications', 'events', k], v)} label={label(k)} />)}
        </div>
        <div className="form-grid">
          <Field label="Ignore price changes smaller than (%)"><input type="number" step="0.1" value={s.price_change_min_percent} onChange={e => setPath(['price_change_min_percent'], e.target.value)} /></Field>
          <Field label="Restock alert cooldown (minutes)" hint="Stops repeat alerts when stock flickers."><input type="number" value={s.restock_alert_cooldown_minutes} onChange={e => setPath(['restock_alert_cooldown_minutes'], e.target.value)} /></Field>
        </div>
        <div className="row">
          <button className="btn-primary" onClick={() => save({ notifications: n, price_change_min_percent: Number(s.price_change_min_percent), restock_alert_cooldown_minutes: Number(s.restock_alert_cooldown_minutes) })}>Save alerts</button>
          <button onClick={async () => { await save({ notifications: n }); const r = await post('/settings/test-notification'); flash('Test sent: ' + (Object.entries(r.channels).map(([c, v]) => `${c} ${v}`).join(', ') || 'dashboard only (no channels enabled)')) }}>Send test alert</button>
        </div>
      </div>

      <div className="card grid">
        <h2>General</h2>
        <Field label="Time zone"><input value={s.timezone} onChange={e => setPath(['timezone'], e.target.value)} placeholder="America/New_York" /></Field>
        <div><button className="btn-primary" onClick={() => save({ timezone: s.timezone })}>Save</button></div>
      </div>

      <Account onLogout={onLogout} />
    </div>
  )
}

function Account({ onLogout }) {
  const [f, setF] = useState({ current_password: '', new_password: '', confirm: '' })
  const [msg, setMsg] = useState('')
  const change = async () => {
    if (f.new_password !== f.confirm) return setMsg("New passwords don't match")
    try { await post('/auth/change-password', { current_password: f.current_password, new_password: f.new_password }); setMsg('Password changed. Other devices were logged out.'); setF({ current_password: '', new_password: '', confirm: '' }) }
    catch (e) { setMsg(e.message) }
  }
  return (
    <div className="card grid">
      <h2>Account & security</h2>
      <div className="form-grid">
        <Field label="Current password"><input type="password" autoComplete="current-password" value={f.current_password} onChange={e => setF({ ...f, current_password: e.target.value })} /></Field>
        <Field label="New password" hint="At least 12 characters."><input type="password" autoComplete="new-password" value={f.new_password} onChange={e => setF({ ...f, new_password: e.target.value })} /></Field>
        <Field label="Confirm new password"><input type="password" autoComplete="new-password" value={f.confirm} onChange={e => setF({ ...f, confirm: e.target.value })} /></Field>
      </div>
      {msg && <div className="banner blue" style={{ margin: 0 }}>{msg}</div>}
      <div className="row">
        <button className="btn-primary" onClick={change}>Change password</button>
        <button onClick={() => post('/auth/logout-everywhere').then(onLogout)}>Log out all devices</button>
      </div>
    </div>
  )
}
