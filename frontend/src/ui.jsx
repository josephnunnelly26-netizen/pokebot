import { useEffect, useState, useCallback } from 'react'

export function Thumb({ src, size }) {
  const [bad, setBad] = useState(false)
  const st = size ? { width: size, height: size } : null
  if (!src || bad) return <div className="thumb ph" style={st}>🎴</div>
  return <img className="thumb" style={st} src={src} alt="" loading="lazy" referrerPolicy="no-referrer" onError={() => setBad(true)} />
}

export function Toggle({ checked, onChange, label, disabled }) {
  return (
    <label className="toggle" style={{ opacity: disabled ? 0.5 : 1 }}>
      <input type="checkbox" checked={!!checked} disabled={disabled} onChange={e => onChange(e.target.checked)} />
      <span className="track" />
      {label && <span>{label}</span>}
    </label>
  )
}

export function Field({ label, hint, children, style }) {
  return (
    <label className="field" style={style}>
      <span>{label}</span>
      {children}
      {hint && <span className="hint">{hint}</span>}
    </label>
  )
}

export function Badge({ color = '', children }) {
  return <span className={'badge ' + color}>{children}</span>
}

export function Modal({ title, onClose, children, wide }) {
  useEffect(() => {
    const k = e => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [onClose])
  return (
    <div className="modal-bg" onMouseDown={e => e.target === e.currentTarget && onClose()}>
      <div className="modal" style={wide ? { maxWidth: 1100 } : null}>
        <header>
          <h2 style={{ margin: 0 }}>{title}</h2>
          <button className="btn-sm" onClick={onClose} aria-label="Close">✕</button>
        </header>
        {children}
      </div>
    </div>
  )
}

export function Stat({ label, value, sub, tone }) {
  return (
    <div className={'card stat ' + (tone || '')}>
      <div className="label">{label}</div>
      <div className="value">{value}</div>
      {sub && <div className="sub">{sub}</div>}
    </div>
  )
}

// Loads data and refreshes it every `every` ms.
export function useData(loader, deps = [], every = 0) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const reload = useCallback(() => loader().then(d => { setData(d); setError(null) }).catch(setError), deps) // eslint-disable-line
  useEffect(() => {
    reload()
    if (!every) return
    const t = setInterval(reload, every)
    return () => clearInterval(t)
  }, [reload, every])
  return [data, reload, error, setData]
}

export function Sparkline({ points }) {
  if (!points || points.length < 2) return <div className="muted small">Not enough price history yet.</div>
  const w = 600, h = 120, pad = 8
  const xs = points.map(p => new Date(p.ts).getTime())
  const ys = points.map(p => p.price)
  const [x0, x1] = [Math.min(...xs), Math.max(...xs)]
  const [y0, y1] = [Math.min(...ys), Math.max(...ys)]
  const sx = x => pad + ((x - x0) / (x1 - x0 || 1)) * (w - 2 * pad)
  const sy = y => h - pad - ((y - y0) / (y1 - y0 || 1)) * (h - 2 * pad)
  const d = points.map((p, i) => `${i ? 'L' : 'M'}${sx(xs[i]).toFixed(1)},${sy(ys[i]).toFixed(1)}`).join(' ')
  return (
    <div>
      <svg className="spark" viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none">
        <path d={d} fill="none" stroke="var(--accent)" strokeWidth="2.5" vectorEffect="non-scaling-stroke" />
      </svg>
      <div className="row small muted" style={{ justifyContent: 'space-between' }}>
        <span>Low ${y0.toFixed(2)}</span><span>High ${y1.toFixed(2)}</span>
      </div>
    </div>
  )
}
