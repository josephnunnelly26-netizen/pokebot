import { useMemo, useState } from 'react'
import { get } from '../api'
import { Badge, useData } from '../ui'
import { label, money, when } from '../util'

const TABS = [['restocks', 'Restocks & stock'], ['prices', 'Prices'], ['purchases', 'Purchases'], ['notifications', 'Notifications'], ['logs', 'Activity log']]
const LEVEL = { info: 'blue', warning: 'orange', error: 'red', critical: 'red' }

export default function History() {
  const [tab, setTab] = useState('restocks')
  const [q, setQ] = useState('')
  const path = { restocks: '/history/restocks', prices: '/history/prices', purchases: '/purchases', notifications: '/notifications?limit=300', logs: '/logs' }[tab]
  const [rows] = useData(() => get(path), [path], 15000)
  const filtered = useMemo(() => {
    const n = q.toLowerCase()
    return (rows || []).filter(r => !n || JSON.stringify(r).toLowerCase().includes(n))
  }, [rows, q])
  return (
    <div className="grid">
      <div className="topbar"><h1 className="grow">History</h1><input style={{ maxWidth: 260 }} placeholder="Filter…" value={q} onChange={e => setQ(e.target.value)} /></div>
      <div className="tabs">{TABS.map(([k, l]) => <button key={k} className={tab === k ? 'active' : ''} onClick={() => setTab(k)}>{l}</button>)}</div>
      {!rows && <div className="muted">Loading…</div>}
      <div className="table-wrap">
        <table>
          {tab === 'restocks' && <>
            <thead><tr><th>When</th><th>Product</th><th>Store</th><th>Change</th><th>Price</th></tr></thead>
            <tbody>{filtered.map((r, i) => <tr key={i}><td className="small">{when(r.ts)}</td><td>{r.name}</td><td className="small">{r.retailer_key}</td><td><Badge color={r.in_stock ? 'green' : 'red'}>{r.is_restock ? 'RESTOCK' : label(r.status)}</Badge></td><td className="num">{money(r.price)}</td></tr>)}</tbody>
          </>}
          {tab === 'prices' && <>
            <thead><tr><th>When</th><th>Product</th><th>Store</th><th>Old</th><th>New</th></tr></thead>
            <tbody>{filtered.map((r, i) => <tr key={i}><td className="small">{when(r.ts)}</td><td>{r.name}</td><td className="small">{r.retailer_key}</td><td className="num muted">{money(r.old_price)}</td>
              <td className="num" style={{ color: r.old_price == null ? undefined : r.price < r.old_price ? 'var(--green)' : 'var(--red)' }}>{money(r.price)}</td></tr>)}</tbody>
          </>}
          {tab === 'purchases' && <>
            <thead><tr><th>When</th><th>Product</th><th>Qty</th><th>Total</th><th>Source</th><th>Status</th></tr></thead>
            <tbody>{filtered.map(r => <tr key={r.id}><td className="small">{when(r.ts)}</td><td>{r.product_name}</td><td>{r.quantity}</td><td className="num">{money(r.total_cost)}</td><td className="small">{label(r.source)}</td><td><Badge>{label(r.status)}</Badge></td></tr>)}</tbody>
          </>}
          {tab === 'notifications' && <>
            <thead><tr><th>When</th><th>Type</th><th>Alert</th><th>Price</th><th>Sent to</th></tr></thead>
            <tbody>{filtered.map(n => <tr key={n.id}><td className="small">{when(n.ts)}</td><td><Badge color={n.event === 'restock' ? 'green' : n.event.includes('fail') || n.event === 'critical' ? 'red' : 'blue'}>{label(n.event)}</Badge></td>
              <td><div>{n.url ? <a href={n.url} target="_blank" rel="noopener noreferrer">{n.title}</a> : n.title}</div><div className="small muted">{n.message}</div></td><td className="num">{money(n.price)}</td>
              <td className="small">{Object.entries(n.channels || {}).map(([c, s]) => <div key={c} style={{ color: s === 'sent' ? undefined : '#fca5a5' }}>{c}: {s}</div>)}{!Object.keys(n.channels || {}).length && <span className="muted">dashboard</span>}</td></tr>)}</tbody>
          </>}
          {tab === 'logs' && <>
            <thead><tr><th>When</th><th>Level</th><th>Source</th><th>Message</th></tr></thead>
            <tbody>{filtered.map(l => <tr key={l.id}><td className="small" style={{ whiteSpace: 'nowrap' }}>{when(l.ts)}</td><td><Badge color={LEVEL[l.level]}>{l.level}</Badge></td><td className="small muted">{l.source}</td><td className="small">{l.message}</td></tr>)}</tbody>
          </>}
        </table>
        {rows && filtered.length === 0 && <div className="empty">Nothing here yet.</div>}
      </div>
    </div>
  )
}
