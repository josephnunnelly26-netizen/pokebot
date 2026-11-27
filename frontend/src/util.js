export const money = v => (v === null || v === undefined || v === '' ? '—' : '$' + Number(v).toFixed(2))

export function ago(iso) {
  if (!iso) return 'never'
  const s = Math.round((Date.now() - new Date(iso).getTime()) / 1000)
  if (s < 0) return 'in ' + fmtDur(-s)
  if (s < 5) return 'just now'
  return fmtDur(s) + ' ago'
}
export function fmtDur(s) {
  if (s < 60) return s + 's'
  if (s < 3600) return Math.round(s / 60) + 'm'
  if (s < 86400) return Math.round(s / 3600) + 'h'
  return Math.round(s / 86400) + 'd'
}
export const when = iso => (iso ? new Date(iso).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : '—')
export const bytes = b => (b ? (b / 1024 ** 3).toFixed(1) + ' GB' : '—')

export const label = s => (s || '').replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase())

export const MODE_INFO = {
  monitor_only: 'Just watch and record history. No alerts.',
  alert: 'Send an alert with the product link.',
  open_page: 'Alert, and an open dashboard pops the product page open.',
  cart_assist: "Alert with the store's add-to-cart link where it has one (fastest manual checkout).",
  human_confirm: 'Run all price/budget checks, then wait for you to tap Approve.',
  auto_checkout: 'Buy automatically, only at stores with an approved checkout interface and only with the purchasing switch on. Otherwise it asks for approval.',
}

export const CATEGORY_LABEL = {
  etb: 'Elite Trainer Box', booster_box: 'Booster Box', booster_bundle: 'Booster Bundle', tin: 'Tin',
  collection_box: 'Collection Box', blister: 'Blister', upc: 'Ultra-Premium Collection',
  pokemon_center_exclusive: 'Pokémon Center Exclusive', japanese: 'Japanese', other_tcg: 'Other TCG',
  other_collectible: 'Other Collectible',
}

export function stockBadge(p) {
  if (!p.enabled) return ['Paused', '']
  if (p.watch === 'manual') return ['Manual watch', 'purple']
  if (p.stock_status === 'manual') return ['Manual watch', 'blue']
  if (p.consecutive_errors && p.stock_status === 'error') return ['Error', 'red']
  if (p.in_stock === true) return [p.stock_status === 'preorder' ? 'Pre-order' : p.stock_status === 'limited' ? 'Limited' : 'In stock', 'green']
  if (p.in_stock === false) return [label(p.stock_status) || 'Out of stock', 'red']
  return ['Unknown', 'orange']
}

export const PRIORITY_COLOR = { critical: 'red', high: 'orange', normal: 'blue', low: '' }
