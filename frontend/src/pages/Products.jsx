import { useMemo, useState } from 'react'
import { del, get, post, put } from '../api'
import { Badge, Field, Modal, Sparkline, Thumb, Toggle, useData } from '../ui'
import { CATEGORY_LABEL, MODE_INFO, PRIORITY_COLOR, ago, label, money, stockBadge, when } from '../util'

const BLANK = {
  name: '', retailer_key: 'bestbuy', url: '', sku: '', upc: '', keywords: '', image_url: '', category: 'etb',
  language: 'english', msrp: '', max_price: '', max_quantity: 1, priority: 'normal', interval_seconds: 60,
  notify: true, notify_price_change: true, purchase_mode: 'alert', budget: '', enabled: true, notes: '',
}
const PRIO_ORDER = { critical: 4, high: 3, normal: 2, low: 1 }

export default function Products() {
  const [products, reload] = useData(() => get('/products'), [], 15000)
  const [retailers] = useData(() => get('/retailers'))
  const [meta] = useData(() => get('/products/meta'))
  const [q, setQ] = useState('')
  const [fRetailer, setFR] = useState('')
  const [fStatus, setFS] = useState('')
  const [fCat, setFC] = useState('')
  const [sort, setSort] = useState({ key: 'priority', dir: -1 })
  const [editing, setEditing] = useState(null)
  const [viewing, setViewing] = useState(null)
  const [selected, setSelected] = useState(new Set())
  const [msg, setMsg] = useState('')

  const rows = useMemo(() => {
    if (!products) return []
    const needle = q.trim().toLowerCase()
    let r = products.filter(p =>
      (!needle || [p.name, p.sku, p.upc, p.keywords, p.retailer_name].join(' ').toLowerCase().includes(needle)) &&
      (!fRetailer || p.retailer_key === fRetailer) &&
      (!fCat || p.category === fCat) &&
      (!fStatus || (fStatus === 'in' && p.in_stock) || (fStatus === 'out' && p.in_stock === false) ||
        (fStatus === 'error' && p.consecutive_errors > 0) || (fStatus === 'paused' && !p.enabled)))
    const val = p => sort.key === 'priority' ? PRIO_ORDER[p.priority] : sort.key === 'stock' ? (p.in_stock ? 2 : p.in_stock === false ? 0 : 1) : p[sort.key] ?? ''
    return [...r].sort((a, b) => (val(a) > val(b) ? 1 : val(a) < val(b) ? -1 : 0) * sort.dir)
  }, [products, q, fRetailer, fStatus, fCat, sort])

  const flash = m => { setMsg(m); setTimeout(() => setMsg(''), 4000) }
  const act = async (fn, okMsg) => { try { await fn(); okMsg && flash(okMsg); reload() } catch (e) { flash('⚠ ' + e.message) } }
  const th = (key, text) => <th onClick={() => setSort(s => ({ key, dir: s.key === key ? -s.dir : 1 }))}>{text}{sort.key === key ? (sort.dir > 0 ? ' ▲' : ' ▼') : ''}</th>
  const toggleSel = id => setSelected(s => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n })
  const bulk = action => act(async () => { if (action === 'delete' && !confirm(`Delete ${selected.size} products?`)) return; await post('/products/bulk', { ids: [...selected], action }); setSelected(new Set()) }, 'Done')

  const Actions = ({ p, compact }) => (
    <>
      {!compact && <button className="btn-sm" onClick={() => setViewing(p.id)}>Details</button>}
      <button className="btn-sm" title="Edit" onClick={() => setEditing(p)}>{compact ? '✎' : 'Edit'}</button>
      <button className="btn-sm" title={p.enabled ? 'Pause' : 'Resume'} onClick={() => act(() => post(`/products/${p.id}/${p.enabled ? 'pause' : 'resume'}`))}>{compact ? (p.enabled ? '❚❚' : '▶') : (p.enabled ? 'Pause' : 'Resume')}</button>
      <button className="btn-sm" title="Check now" onClick={() => act(() => post(`/products/${p.id}/check-now`), 'Check queued')}>↻</button>
      <button className="btn-sm" title="Duplicate" onClick={() => act(() => post(`/products/${p.id}/duplicate`), 'Copied (paused so you can edit it)')}>⧉</button>
      <button className="btn-sm btn-danger" title="Delete" onClick={() => confirm(`Delete "${p.name}"?`) && act(() => del(`/products/${p.id}`), 'Deleted')}>🗑</button>
    </>
  )

  return (
    <div className="grid">
      <div className="topbar">
        <h1 className="grow">Products</h1>
        <button className="btn-primary" onClick={() => setEditing({ ...BLANK })}>＋ Add product</button>
      </div>
      {msg && <div className="banner blue">{msg}</div>}
      <div className="card row">
        <input style={{ flex: '2 1 220px' }} placeholder="Search name, SKU, UPC, keyword…" value={q} onChange={e => setQ(e.target.value)} />
        <select style={{ flex: '1 1 140px' }} value={fRetailer} onChange={e => setFR(e.target.value)}>
          <option value="">All stores</option>
          {retailers?.map(r => <option key={r.key} value={r.key}>{r.name}</option>)}
        </select>
        <select style={{ flex: '1 1 130px' }} value={fStatus} onChange={e => setFS(e.target.value)}>
          <option value="">Any status</option><option value="in">In stock</option><option value="out">Out of stock</option>
          <option value="error">Errors</option><option value="paused">Paused</option>
        </select>
        <select style={{ flex: '1 1 150px' }} value={fCat} onChange={e => setFC(e.target.value)}>
          <option value="">All types</option>
          {meta?.categories.map(c => <option key={c} value={c}>{CATEGORY_LABEL[c] || label(c)}</option>)}
        </select>
      </div>
      {selected.size > 0 && (
        <div className="card row">
          <b>{selected.size} selected</b>
          <button className="btn-sm" onClick={() => bulk('pause')}>Pause</button>
          <button className="btn-sm" onClick={() => bulk('resume')}>Resume</button>
          <button className="btn-sm btn-danger" onClick={() => bulk('delete')}>Delete</button>
          <button className="btn-sm" onClick={() => setSelected(new Set())}>Clear</button>
        </div>
      )}
      {!products && <div className="muted">Loading…</div>}
      {products && rows.length === 0 && <div className="card empty">{products.length ? 'No products match your filters.' : 'No products yet. Tap "Add product" to start watching one.'}</div>}

      {rows.length > 0 && (
        <div className="table-wrap desk-only">
          <table>
            <thead><tr>
              <th style={{ width: 30 }}><input type="checkbox" checked={selected.size === rows.length} onChange={e => setSelected(e.target.checked ? new Set(rows.map(r => r.id)) : new Set())} /></th>
              {th('name', 'Product')}{th('retailer_name', 'Store')}{th('price', 'Price')}{th('msrp', 'MSRP')}{th('stock', 'Stock')}
{th('priority', 'Priority')}{th('last_checked_at', 'Checked')}<th />
            </tr></thead>
            <tbody>
              {rows.map(p => {
                const [st, color] = stockBadge(p)
                return (
                  <tr key={p.id} style={{ opacity: p.enabled ? 1 : 0.55 }}>
                    <td><input type="checkbox" checked={selected.has(p.id)} onChange={() => toggleSel(p.id)} /></td>
                    <td>
                      <div className="row" style={{ flexWrap: 'nowrap' }}>
                        <Thumb src={p.image_url} />
                        <div style={{ minWidth: 0 }}>
                          <a className="pname" style={{ color: 'var(--text)', cursor: 'pointer' }} onClick={() => setViewing(p.id)}>{p.name}</a>
                          <div className="small muted">{CATEGORY_LABEL[p.category] || label(p.category)} · {label(p.purchase_mode)}{p.sku && ` · SKU ${p.sku}`}{p.url && <> · <a href={p.url} target="_blank" rel="noopener noreferrer">link ↗</a></>}</div>
                        </div>
                      </div>
                    </td>
                    <td className="small">{p.retailer_name}</td>
                    <td className="num">{money(p.price)}{p.max_price && p.price > p.max_price ? <div><Badge color="red">over max</Badge></div> : null}</td>
                    <td className="num muted">{money(p.msrp)}</td>
                    <td><Badge color={color}>{st}</Badge>{p.last_error && <div className="small" style={{ color: '#fca5a5', maxWidth: 220 }} title={p.last_error}>{p.last_error.slice(0, 60)}</div>}</td>
                    <td><Badge color={PRIORITY_COLOR[p.priority]}>{label(p.priority)}</Badge></td>
                    <td className="small muted">{ago(p.last_checked_at)}</td>
                    <td><div className="row" style={{ flexWrap: 'nowrap', gap: 4 }}><Actions p={p} compact /></div></td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      <div className="plist" style={{ display: rows.length ? undefined : 'none' }}>
        {rows.map(p => {
          const [st, color] = stockBadge(p)
          return (
            <div key={p.id} className="card pcard" style={{ opacity: p.enabled ? 1 : 0.6, display: 'none' }} data-mobile>
              <Thumb src={p.image_url} />
              <div style={{ minWidth: 0 }}>
                <div className="pname">{p.name}</div>
                <div className="meta">
                  <Badge color={color}>{st}</Badge>
                  <span className="num">{money(p.price)}</span>
                  <span className="small muted">{p.retailer_name}</span>
                  <Badge color={PRIORITY_COLOR[p.priority]}>{label(p.priority)}</Badge>
                </div>
                <div className="small muted">Checked {ago(p.last_checked_at)}{p.sku && ` · SKU ${p.sku}`}</div>
              </div>
              <div className="actions">
                {(p.cart_url || p.url) && <a className="btn btn-sm btn-primary" href={p.cart_url || p.url} target="_blank" rel="noopener noreferrer">Open</a>}
                <Actions p={p} />
              </div>
            </div>
          )
        })}
      </div>
      <style>{`@media (max-width: 1180px) { [data-mobile] { display: grid !important; } .desk-only { display: none; } }`}</style>

      {editing && <ProductForm initial={editing} retailers={retailers || []} meta={meta} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload(); flash('Saved') }} />}
      {viewing && <ProductDetail id={viewing} onClose={() => setViewing(null)} />}
    </div>
  )
}

function ProductForm({ initial, retailers, meta, onClose, onSaved }) {
  const [f, setF] = useState({ ...BLANK, ...initial })
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k, v) => setF(x => ({ ...x, [k]: v }))
  const r = retailers.find(x => x.key === f.retailer_key)
  const numOrNull = v => (v === '' || v === null || v === undefined ? null : Number(v))
  const save = async () => {
    setBusy(true); setErr('')
    const body = { ...f, msrp: numOrNull(f.msrp), max_price: numOrNull(f.max_price), budget: numOrNull(f.budget),
      max_quantity: Number(f.max_quantity) || 1, interval_seconds: Number(f.interval_seconds) || 60 }
    for (const k of ['id', 'retailer_name', 'price', 'in_stock', 'stock_status', 'seen_title', 'cart_url', 'last_checked_at', 'last_success_at', 'next_check_at', 'last_restock_at', 'consecutive_errors', 'last_error', 'check_count', 'created_at']) delete body[k]
    try {
      initial.id ? await put(`/products/${initial.id}`, body) : await post('/products', body)
      onSaved()
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  const idHint = { bestbuy: 'Best Buy SKU: the number after "skuId=" in the link (required).', walmart: 'Walmart item ID: the number at the end of the product link (required).', amazon: 'Amazon ASIN, e.g. B0CXXXXXXX (used for the cart link).' }[f.retailer_key] || 'Optional for this store.'
  return (
    <Modal title={initial.id ? 'Edit product' : 'Add product'} onClose={onClose}>
      <div className="grid" style={{ gap: 18 }}>
        <section>
          <h3>Product</h3>
          <div className="form-grid">
            <Field label="Name"><input value={f.name} onChange={e => set('name', e.target.value)} placeholder="Prismatic Evolutions ETB" /></Field>
            <Field label="Store">
              <select value={f.retailer_key} onChange={e => set('retailer_key', e.target.value)}>
                {retailers.map(x => <option key={x.key} value={x.key}>{x.name}{!x.enabled ? ' (disabled)' : ''}</option>)}
              </select>
            </Field>
            <Field label="Type">
              <select value={f.category} onChange={e => set('category', e.target.value)}>
                {(meta?.categories || []).map(c => <option key={c} value={c}>{CATEGORY_LABEL[c] || label(c)}</option>)}
              </select>
            </Field>
            <Field label="Language">
              <select value={f.language} onChange={e => set('language', e.target.value)}>
                {['english', 'japanese', 'korean', 'chinese', 'other'].map(l => <option key={l} value={l}>{label(l)}</option>)}
              </select>
            </Field>
            <Field label="Product link" style={{ gridColumn: '1 / -1' }}><input value={f.url} onChange={e => set('url', e.target.value)} placeholder="https://…" /></Field>
            <Field label="SKU / item ID / ASIN" hint={idHint}><input value={f.sku} onChange={e => set('sku', e.target.value)} /></Field>
            <Field label="UPC" hint="The barcode number. Optional."><input value={f.upc} onChange={e => set('upc', e.target.value)} /></Field>
            <Field label="Keywords" hint="Comma separated. The store's product title must contain all of them before a purchase starts."><input value={f.keywords} onChange={e => set('keywords', e.target.value)} placeholder="elite trainer box, prismatic" /></Field>
            <Field label="Image link" hint="Filled in automatically for Best Buy & Walmart."><input value={f.image_url} onChange={e => set('image_url', e.target.value)} placeholder="https://…" /></Field>
          </div>
          {r && <p className="small muted" style={{ marginBottom: 0 }}>{r.name}: {r.description}</p>}
        </section>
        <section>
          <h3>Monitoring</h3>
          <div className="form-grid">
            <Field label="Priority" hint="Higher priority products are checked first.">
              <select value={f.priority} onChange={e => set('priority', e.target.value)}>
                {['critical', 'high', 'normal', 'low'].map(p => <option key={p} value={p}>{label(p)}</option>)}
              </select>
            </Field>
            <Field label="Check every (seconds)" hint={r ? `${r.name} minimum: ${r.min_interval_seconds}s` : ''}><input type="number" min="5" value={f.interval_seconds} onChange={e => set('interval_seconds', e.target.value)} /></Field>
            <Field label="MSRP ($)"><input type="number" step="0.01" value={f.msrp ?? ''} onChange={e => set('msrp', e.target.value)} /></Field>
            <div className="grid" style={{ gap: 10, alignContent: 'center' }}>
              <Toggle checked={f.enabled} onChange={v => set('enabled', v)} label="Monitoring on" />
              <Toggle checked={f.notify} onChange={v => set('notify', v)} label="Restock alerts" />
              <Toggle checked={f.notify_price_change} onChange={v => set('notify_price_change', v)} label="Price-change alerts" />
            </div>
          </div>
        </section>
        <section>
          <h3>When it restocks</h3>
          <div className="form-grid">
            <Field label="Action" hint={MODE_INFO[f.purchase_mode]} style={{ gridColumn: '1 / -1' }}>
              <select value={f.purchase_mode} onChange={e => set('purchase_mode', e.target.value)}>
                {(meta?.purchase_modes || []).map(m => <option key={m} value={m}>{label(m)}</option>)}
              </select>
            </Field>
            <Field label="Max price per item ($)" hint="Never buy above this."><input type="number" step="0.01" value={f.max_price ?? ''} onChange={e => set('max_price', e.target.value)} /></Field>
            <Field label="Max quantity" hint="Per 24 hours, including pending."><input type="number" min="1" value={f.max_quantity} onChange={e => set('max_quantity', e.target.value)} /></Field>
            <Field label="Budget for this product ($)" hint="Lifetime spending cap. Blank = none."><input type="number" step="0.01" value={f.budget ?? ''} onChange={e => set('budget', e.target.value)} /></Field>
          </div>
          {f.purchase_mode === 'auto_checkout' && r && !r.supports_checkout && <div className="banner orange" style={{ marginTop: 10 }}>{r.name} has no approved checkout interface, so this will ask for your approval and give you the cart link instead.</div>}
        </section>
        <Field label="Notes"><textarea value={f.notes} onChange={e => set('notes', e.target.value)} /></Field>
        {err && <div className="banner red">{err}</div>}
        <div className="row end">
          <button onClick={onClose}>Cancel</button>
          <button className="btn-primary" disabled={busy || !f.name} onClick={save}>{busy ? 'Saving…' : 'Save'}</button>
        </div>
      </div>
    </Modal>
  )
}

function ProductDetail({ id, onClose }) {
  const [p] = useData(() => get(`/products/${id}`), [id], 15000)
  return (
    <Modal title={p ? p.name : 'Loading…'} onClose={onClose}>
      {p && (
        <div className="grid">
          <div className="row" style={{ alignItems: 'flex-start' }}>
            <Thumb src={p.image_url} size={96} />
            <div className="grid" style={{ gap: 4, flex: 1 }}>
              <div><Badge color={stockBadge(p)[1]}>{stockBadge(p)[0]}</Badge> <span className="num" style={{ fontSize: 20, fontWeight: 700, marginLeft: 6 }}>{money(p.price)}</span> <span className="muted">MSRP {money(p.msrp)}</span></div>
              <div className="small muted">Store title: {p.seen_title || '—'}</div>
              <div className="small muted">Checked {p.check_count} times · last {ago(p.last_checked_at)} · next {ago(p.next_check_at)}</div>
              {p.last_error && <div className="small" style={{ color: '#fca5a5' }}>Last error: {p.last_error}</div>}
              <div className="row">
                {p.url && <a className="btn btn-sm" href={p.url} target="_blank" rel="noopener noreferrer">Product page ↗</a>}
                {p.cart_url && <a className="btn btn-sm btn-primary" href={p.cart_url} target="_blank" rel="noopener noreferrer">Cart link ↗</a>}
              </div>
            </div>
          </div>
          <div className="card"><h3>Price history</h3><Sparkline points={[...p.price_history].reverse()} /></div>
          <div className="card">
            <h3>Stock changes</h3>
            {p.stock_history.length === 0 && <div className="muted small">No changes yet.</div>}
            {p.stock_history.slice(0, 30).map((s, i) => (
              <div className="list-item small" key={i}>
                <Badge color={s.in_stock ? 'green' : 'red'}>{s.is_restock ? 'RESTOCK' : label(s.status)}</Badge>
                <span className="grow num">{money(s.price)}</span><span className="muted">{when(s.ts)}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </Modal>
  )
}
