import { useState } from 'react'
import { del, get, post, put } from '../api'
import { Badge, Field, Modal, Stat, useData } from '../ui'
import { ago, label, money, when } from '../util'

const REQ_COLOR = { pending: 'orange', approved: 'blue', processing: 'blue', completed: 'green', blocked: 'red', failed: 'red', rejected: '', expired: '', cancelled: '' }

export default function Purchases() {
  const [tab, setTab] = useState('approvals')
  const [reqs, reloadReqs] = useData(() => get('/purchase-requests'), [], 5000)
  const [purchases, reloadP] = useData(() => get('/purchases'), [], 20000)
  const [budget, reloadB] = useData(() => get('/budget'), [], 20000)
  const [editing, setEditing] = useState(null)
  const [bought, setBought] = useState(null)
  const reloadAll = () => { reloadReqs(); reloadP(); reloadB() }
  const pending = reqs?.filter(r => r.status === 'pending' || r.status === 'approved') || []

  const approve = async r => {
    try {
      const res = await post(`/purchase-requests/${r.id}/approve`)
      if (res.open_url) window.open(res.open_url, '_blank', 'noopener')
      alertMsg(res.message)
    } catch (e) { alertMsg(e.message) }
    reloadAll()
  }
  const [msg, setMsg] = useState('')
  const alertMsg = m => { setMsg(m); setTimeout(() => setMsg(''), 6000) }
  const t = budget?.totals

  return (
    <div className="grid">
      <div className="topbar">
        <h1 className="grow">Purchases</h1>
        <button className="btn-primary" onClick={() => setEditing({})}>＋ Record purchase</button>
      </div>
      {msg && <div className="banner blue">{msg}</div>}
      {t && (
        <div className="grid stats">
          <Stat label="Total spent" value={money(t.cost)} sub={`${money(t.tax)} tax · ${money(t.shipping)} shipping`} />
          <Stat label="Units bought" value={t.units} sub={`${t.units_on_hand} on hand · ${t.units_sold} sold`} />
          <Stat label="Inventory cost" value={money(t.inventory_cost)} />
          <Stat label="Sales revenue" value={money(t.revenue)} />
          <Stat label="Realized profit" value={money(t.realized_profit)} tone={t.realized_profit >= 0 ? 'good' : 'bad'} />
          <Stat label="Est. profit (unsold)" value={money(t.est_profit_unsold)} tone={t.est_profit_unsold >= 0 ? 'good' : 'bad'} sub="after marketplace fees" />
        </div>
      )}
      <div className="tabs">
        {[['approvals', `Approvals${pending.length ? ` (${pending.length})` : ''}`], ['orders', 'Orders & inventory'], ['log', 'All requests']].map(([k, l]) =>
          <button key={k} className={tab === k ? 'active' : ''} onClick={() => setTab(k)}>{l}</button>)}
      </div>

      {tab === 'approvals' && (
        <div className="grid">
          {pending.length === 0 && <div className="card empty">Nothing waiting. Products set to "Human confirm" show up here when they restock.</div>}
          {pending.map(r => (
            <div className="card grid" key={r.id} style={{ gap: 10 }}>
              <div className="row" style={{ justifyContent: 'space-between' }}>
                <div><div className="pname">{r.product_name}</div><div className="small muted">{r.retailer_key} · {ago(r.created_at)}{r.expires_at && r.status === 'pending' && ` · expires ${ago(r.expires_at)}`}</div></div>
                <Badge color={REQ_COLOR[r.status]}>{label(r.status)}</Badge>
              </div>
              <div className="row num"><b style={{ fontSize: 20 }}>{money(r.est_total)}</b><span className="muted small">{r.quantity} × {money(r.unit_price)} + {money(r.est_tax)} tax + {money(r.est_shipping)} shipping (estimated)</span></div>
              <Steps steps={r.steps} />
              {r.result && <div className="small muted">{r.result}</div>}
              <div className="row">
                {r.status === 'pending' && <button className="btn-green btn-big" onClick={() => approve(r)}>✓ Approve</button>}
                {(r.cart_url || r.url) && <a className="btn btn-big" href={r.cart_url || r.url} target="_blank" rel="noopener noreferrer">Open {r.cart_url ? 'cart' : 'page'} ↗</a>}
                {r.status === 'approved' && <button className="btn-primary btn-big" onClick={() => setBought(r)}>I bought it</button>}
                <button className="btn-danger" onClick={() => post(`/purchase-requests/${r.id}/reject`).then(reloadAll)}>Reject</button>
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === 'orders' && (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Date</th><th>Product</th><th>Qty</th><th>Total cost</th><th>Status</th><th>Sold</th><th>Est. resale</th><th>Profit</th><th /></tr></thead>
            <tbody>
              {purchases?.length === 0 && <tr><td colSpan="9" className="empty">No purchases recorded yet.</td></tr>}
              {purchases?.map(p => (
                <tr key={p.id}>
                  <td className="small">{when(p.ts)}</td>
                  <td><div className="pname">{p.product_name}</div><div className="small muted">{p.retailer_key} · {label(p.source)}{p.order_number && ` · #${p.order_number}`}</div></td>
                  <td className="num">{p.quantity}</td>
                  <td className="num">{money(p.total_cost)}<div className="small muted">{money(p.cost_per_unit)}/unit</div></td>
                  <td><Badge color={p.status === 'cancelled' || p.status === 'failed' ? 'red' : p.status === 'delivered' ? 'green' : 'blue'}>{label(p.status)}</Badge></td>
                  <td className="num">{p.qty_sold}/{p.quantity}</td>
                  <td className="num">{money(p.est_resale_price)}</td>
                  <td className="num" style={{ color: (p.est_total_profit ?? 0) >= 0 ? 'var(--green)' : 'var(--red)' }}>{money(p.est_total_profit)}</td>
                  <td><div className="row" style={{ flexWrap: 'nowrap', gap: 4 }}><button className="btn-sm" onClick={() => setEditing(p)}>Edit</button><button className="btn-sm btn-danger" onClick={() => confirm('Delete this purchase record?') && del(`/purchases/${p.id}`).then(reloadAll)}>🗑</button></div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'log' && (
        <div className="table-wrap">
          <table>
            <thead><tr><th>When</th><th>Product</th><th>Mode</th><th>Status</th><th>Est. total</th><th>Result</th></tr></thead>
            <tbody>
              {reqs?.length === 0 && <tr><td colSpan="6" className="empty">No purchase attempts yet.</td></tr>}
              {reqs?.map(r => (
                <tr key={r.id}><td className="small">{when(r.created_at)}</td><td>{r.product_name}</td><td className="small">{label(r.mode)}</td>
                  <td><Badge color={REQ_COLOR[r.status]}>{label(r.status)}</Badge></td><td className="num">{money(r.est_total)}</td><td className="small muted">{r.result}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {editing && <PurchaseForm initial={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reloadAll() }} />}
      {bought && <BoughtForm r={bought} onClose={() => setBought(null)} onSaved={() => { setBought(null); reloadAll() }} />}
    </div>
  )
}

function Steps({ steps }) {
  if (!steps?.length) return null
  return <ol className="steps">{steps.map((s, i) => <li key={i} className={s.ok ? '' : 'bad'}>{s.ok ? '✓' : '✗'} <b>{s.step}</b>{s.detail && <span className="muted"> · {s.detail}</span>}</li>)}</ol>
}

function BoughtForm({ r, onClose, onSaved }) {
  const [f, setF] = useState({ unit_price: r.unit_price, quantity: r.quantity, tax: r.est_tax, shipping: r.est_shipping, order_number: '' })
  const [err, setErr] = useState('')
  const save = () => post(`/purchase-requests/${r.id}/bought`, { ...f, unit_price: Number(f.unit_price), quantity: Number(f.quantity), tax: Number(f.tax), shipping: Number(f.shipping) }).then(onSaved).catch(e => setErr(e.message))
  return (
    <Modal title={`Record: ${r.product_name}`} onClose={onClose}>
      <div className="grid">
        <p className="muted small" style={{ margin: 0 }}>Enter what you actually paid (from your order confirmation).</p>
        <div className="form-grid">
          {[['unit_price', 'Price per item ($)'], ['quantity', 'Quantity'], ['tax', 'Tax ($)'], ['shipping', 'Shipping ($)']].map(([k, l]) =>
            <Field key={k} label={l}><input type="number" step="0.01" value={f[k]} onChange={e => setF({ ...f, [k]: e.target.value })} /></Field>)}
          <Field label="Order number"><input value={f.order_number} onChange={e => setF({ ...f, order_number: e.target.value })} /></Field>
        </div>
        {err && <div className="banner red">{err}</div>}
        <div className="row end"><button onClick={onClose}>Cancel</button><button className="btn-primary" onClick={save}>Save purchase</button></div>
      </div>
    </Modal>
  )
}

function PurchaseForm({ initial, onClose, onSaved }) {
  const [f, setF] = useState({ product_name: '', retailer_key: '', quantity: 1, unit_price: '', tax: 0, shipping: 0, order_number: '', status: 'ordered', est_resale_price: '', marketplace_fee_pct: 13.25, qty_sold: 0, sale_revenue: 0, notes: '', ...initial })
  const [err, setErr] = useState('')
  const [over, setOver] = useState(false)
  const set = (k, v) => setF(x => ({ ...x, [k]: v }))
  const save = async force => {
    const n = v => (v === '' || v === null ? null : Number(v))
    const body = { product_id: f.product_id ?? null, product_name: f.product_name, retailer_key: f.retailer_key, category: f.category || '', quantity: Number(f.quantity) || 1,
      unit_price: Number(f.unit_price) || 0, tax: Number(f.tax) || 0, shipping: Number(f.shipping) || 0, order_number: f.order_number, status: f.status,
      est_resale_price: n(f.est_resale_price), marketplace_fee_pct: Number(f.marketplace_fee_pct) || 0, qty_sold: Number(f.qty_sold) || 0,
      sale_revenue: Number(f.sale_revenue) || 0, notes: f.notes }
    try {
      initial.id ? await put(`/purchases/${initial.id}`, body) : await post('/purchases' + (force ? '?force=true' : ''), body)
      onSaved()
    } catch (e) { setErr(e.message); setOver(e.status === 409) }
  }
  return (
    <Modal title={initial.id ? 'Edit purchase' : 'Record a purchase'} onClose={onClose}>
      <div className="grid">
        <div className="form-grid">
          <Field label="Product"><input value={f.product_name} onChange={e => set('product_name', e.target.value)} /></Field>
          <Field label="Store"><input value={f.retailer_key} onChange={e => set('retailer_key', e.target.value)} placeholder="target" /></Field>
          <Field label="Quantity"><input type="number" min="1" value={f.quantity} onChange={e => set('quantity', e.target.value)} /></Field>
          <Field label="Price per item ($)"><input type="number" step="0.01" value={f.unit_price} onChange={e => set('unit_price', e.target.value)} /></Field>
          <Field label="Tax ($)"><input type="number" step="0.01" value={f.tax} onChange={e => set('tax', e.target.value)} /></Field>
          <Field label="Shipping ($)"><input type="number" step="0.01" value={f.shipping} onChange={e => set('shipping', e.target.value)} /></Field>
          <Field label="Order number"><input value={f.order_number} onChange={e => set('order_number', e.target.value)} /></Field>
          <Field label="Status"><select value={f.status} onChange={e => set('status', e.target.value)}>{['ordered', 'shipped', 'delivered', 'cancelled', 'failed'].map(s => <option key={s} value={s}>{label(s)}</option>)}</select></Field>
        </div>
        <h3>Resale tracking</h3>
        <div className="form-grid">
          <Field label="Est. resale price per item ($)"><input type="number" step="0.01" value={f.est_resale_price ?? ''} onChange={e => set('est_resale_price', e.target.value)} /></Field>
          <Field label="Marketplace fee (%)" hint="eBay is about 13.25%; TCGplayer about 10.75% + payment fees."><input type="number" step="0.01" value={f.marketplace_fee_pct} onChange={e => set('marketplace_fee_pct', e.target.value)} /></Field>
          <Field label="Units sold"><input type="number" min="0" value={f.qty_sold} onChange={e => set('qty_sold', e.target.value)} /></Field>
          <Field label="Money received for sold units ($)" hint="After fees and shipping."><input type="number" step="0.01" value={f.sale_revenue} onChange={e => set('sale_revenue', e.target.value)} /></Field>
        </div>
        <Field label="Notes"><textarea value={f.notes} onChange={e => set('notes', e.target.value)} /></Field>
        {err && <div className="banner red">{err}</div>}
        <div className="row end">
          <button onClick={onClose}>Cancel</button>
          {over && <button className="btn-danger" onClick={() => save(true)}>Over budget, save anyway</button>}
          <button className="btn-primary" disabled={!f.product_name} onClick={() => save(false)}>Save</button>
        </div>
      </div>
    </Modal>
  )
}
