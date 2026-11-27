import { get, post } from '../api'
import { Stat, useData, Badge, Thumb } from '../ui'
import { ago, bytes, money, when } from '../util'

export default function Overview() {
  const [d, reload, err] = useData(() => get('/overview'), [], 10000)
  if (err) return <div className="banner red">Couldn't load: {err.message}</div>
  if (!d) return <div className="muted">Loading…</div>
  const s = d.status, c = d.counts, sp = d.spending, srv = d.server
  const memPct = srv.memory_total ? Math.round((100 * srv.memory_used) / srv.memory_total) : null
  const diskPct = srv.disk_total ? Math.round((100 * srv.disk_used) / srv.disk_total) : null
  const togglePause = () => post('/system/pause-monitoring?paused=' + !s.monitoring_paused).then(reload)
  return (
    <div className="grid">
      <div className="topbar">
        <h1 className="grow">Overview</h1>
        <button onClick={togglePause}>{s.monitoring_paused ? '▶ Resume monitoring' : '⏸ Pause monitoring'}</button>
        {!s.emergency_stop
          ? <button className="btn-danger" onClick={() => confirm('Stop all purchasing now and cancel pending approvals?') && post('/system/emergency-stop').then(reload)}>⛔ Emergency stop</button>
          : <button onClick={() => post('/system/clear-emergency-stop').then(reload)}>Clear emergency stop</button>}
      </div>

      {s.emergency_stop && <div className="banner red">⛔ Emergency stop is ON. Nothing will be bought. Alerts still work.</div>}
      {!s.worker.ok && <div className="banner red">🔴 The monitor isn't running (last heartbeat {ago(s.worker.last_heartbeat)}). It should restart automatically within a minute.</div>}
      {s.monitoring_paused && <div className="banner orange">⏸ Monitoring is paused. No stores are being checked.</div>}
      {c.pending_approvals > 0 && <div className="banner blue">✋ {c.pending_approvals} purchase{c.pending_approvals > 1 ? 's' : ''} waiting for your approval. <a className="btn btn-sm btn-primary" href="#/purchases">Review</a></div>}

      <div className="card statusbar">
        <span className="pill"><span className={'led ' + (s.worker.ok ? 'green' : 'red')} />Monitor {s.worker.ok ? 'running' : 'down'}</span>
        <span className="pill"><span className={'led ' + (s.monitoring_paused ? 'orange' : 'green')} />Checks {s.monitoring_paused ? 'paused' : 'active'}</span>
        <span className="pill"><span className={'led ' + (s.purchasing_enabled ? 'green' : '')} />Auto-purchasing {s.purchasing_enabled ? 'ON' : 'off'}</span>
        <span className="pill muted">Heartbeat {ago(s.worker.last_heartbeat)}</span>
      </div>

      <div className="grid stats">
        <Stat label="Products monitored" value={c.products} sub={`${c.retailers_enabled} stores enabled`} />
        <Stat label="Active tasks" value={c.active_tasks} />
        <Stat label="In stock now" value={c.in_stock} tone={c.in_stock ? 'good' : ''} />
        <Stat label="Restocks (24h)" value={c.restocks_24h} sub={`${c.restocks_total} all-time`} />
        <Stat label="Purchases" value={c.purchases} sub={`${c.pending_approvals} awaiting approval`} />
        <Stat label="Spent this month" value={money(sp.monthly.spent)} sub={sp.monthly.limit ? `of ${money(sp.monthly.limit)}` : 'no monthly limit'} />
        <Stat label="Errors (24h)" value={c.errors_24h} tone={c.errors_24h ? 'warn' : ''} sub={`${c.products_with_errors} products failing`} />
      </div>

      <div className="grid two">
        <div className="card">
          <h3>In stock right now</h3>
          {d.in_stock_now.length === 0 && <div className="empty">Nothing in stock right now.</div>}
          {d.in_stock_now.map(p => (
            <div className="list-item" key={p.id}>
              <Thumb src={p.image_url} />
              <div className="grow">
                <div className="pname ellipsis">{p.name}</div>
                <div className="small muted">{p.retailer_name} · {money(p.price)}</div>
              </div>
              <a className="btn btn-sm btn-primary" href={p.cart_url || p.url} target="_blank" rel="noopener noreferrer">Open</a>
            </div>
          ))}
        </div>
        <div className="card">
          <h3>Recent restocks</h3>
          {d.recent_restocks.length === 0 && <div className="empty">No restocks yet. They'll show up here.</div>}
          {d.recent_restocks.map((r, i) => (
            <div className="list-item" key={i}>
              <Badge color="green">RESTOCK</Badge>
              <div className="grow ellipsis">{r.name}</div>
              <div className="small muted num">{money(r.price)} · {when(r.ts)}</div>
            </div>
          ))}
        </div>
      </div>

      <div className="grid two">
        <div className="card">
          <h3>Budgets</h3>
          {['daily', 'weekly', 'monthly', 'total'].map(k => <BudgetBar key={k} name={k} b={sp[k]} />)}
          {sp.reserved > 0 && <div className="small muted" style={{ marginTop: 8 }}>{money(sp.reserved)} held by pending approvals.</div>}
        </div>
        <div className="card">
          <h3>Server health</h3>
          <div className="grid" style={{ gridTemplateColumns: '1fr 1fr', gap: 10 }}>
            <div><div className="muted small">CPU load (1m)</div><div className="num">{srv.load_1m ?? '—'} / {srv.cpus ?? '?'} cores</div></div>
            <div><div className="muted small">Memory</div><div className="num">{bytes(srv.memory_used)} / {bytes(srv.memory_total)} {memPct != null && `(${memPct}%)`}</div></div>
            <div><div className="muted small">Disk</div><div className="num">{bytes(srv.disk_used)} / {bytes(srv.disk_total)} {diskPct != null && `(${diskPct}%)`}</div></div>
            <div><div className="muted small">Web server up</div><div className="num">{Math.round(srv.uptime_seconds / 3600)}h</div></div>
          </div>
          {diskPct > 85 && <div className="banner orange" style={{ marginTop: 10 }}>Disk is almost full. Old backups may need deleting.</div>}
        </div>
      </div>
    </div>
  )
}

function BudgetBar({ name, b }) {
  if (!b.limit) return <div className="row small" style={{ justifyContent: 'space-between', padding: '6px 0' }}><span style={{ textTransform: 'capitalize' }}>{name}</span><span className="muted">{money(b.spent)} spent · no limit</span></div>
  const pct = Math.min(100, b.percent || 0)
  return (
    <div style={{ padding: '6px 0' }}>
      <div className="row small" style={{ justifyContent: 'space-between' }}>
        <span style={{ textTransform: 'capitalize' }}>{name}</span>
        <span className="num">{money(b.spent)} / {money(b.limit)}</span>
      </div>
      <div className={'progress ' + (pct >= 100 ? 'bad' : pct >= 80 ? 'warn' : '')}><div style={{ width: pct + '%' }} /></div>
    </div>
  )
}
