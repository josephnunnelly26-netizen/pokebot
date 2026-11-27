// Phone/desktop pop-ups and sound for new alerts. Polls the server every 5 seconds while the dashboard is open.
import { get } from './api'

let audioCtx = null
export function unlockSound() {
  try {
    audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)()
    if (audioCtx.state === 'suspended') audioCtx.resume()
  } catch { /* no audio */ }
}

export function beep(kind = 'restock') {
  if (!audioCtx) return
  const notes = kind === 'restock' ? [880, 1175, 1568] : kind === 'error' ? [330, 220] : [660, 880]
  const t0 = audioCtx.currentTime
  notes.forEach((f, i) => {
    const o = audioCtx.createOscillator(), g = audioCtx.createGain()
    o.type = 'triangle'; o.frequency.value = f
    g.gain.setValueAtTime(0.0001, t0 + i * 0.16)
    g.gain.exponentialRampToValueAtTime(0.35, t0 + i * 0.16 + 0.02)
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + i * 0.16 + 0.15)
    o.connect(g).connect(audioCtx.destination)
    o.start(t0 + i * 0.16); o.stop(t0 + i * 0.16 + 0.16)
  })
}

export async function askPermission() {
  unlockSound()
  if (!('Notification' in window)) return 'unsupported'
  if (Notification.permission === 'default') return Notification.requestPermission()
  return Notification.permission
}

const LOUD = ['restock', 'approval_needed', 'purchase_success', 'cart']
const BAD = ['purchase_failed', 'monitor_failure', 'critical', 'downtime']

export function startAlertPolling({ onAlert, getPrefs }) {
  let lastId = null
  let stopped = false
  async function tick() {
    if (stopped) return
    try {
      if (lastId === null) {
        const latest = await get('/notifications?limit=1')
        lastId = latest[0]?.id ?? 0
      } else {
        const items = await get('/notifications?after_id=' + lastId)
        for (const n of items) {
          lastId = Math.max(lastId, n.id)
          const prefs = getPrefs()
          onAlert(n)
          if (prefs.sound && (LOUD.includes(n.event) || BAD.includes(n.event))) beep(BAD.includes(n.event) ? 'error' : 'restock')
          if (prefs.enabled && 'Notification' in window && Notification.permission === 'granted') {
            try {
              const note = new Notification(n.title, { body: [n.message, n.price != null ? '$' + n.price.toFixed(2) : ''].filter(Boolean).join(' · '), tag: 'pb-' + n.id, requireInteraction: LOUD.includes(n.event) })
              note.onclick = () => { window.focus(); if (n.url) window.open(n.url, '_blank', 'noopener') }
            } catch { /* some phones only allow notifications from an installed app */ }
          }
          if (n.open_url && n.url && prefs.autoOpen) window.open(n.url, '_blank', 'noopener')
        }
      }
    } catch { /* offline or logged out; try again */ }
    setTimeout(tick, 5000)
  }
  tick()
  return () => { stopped = true }
}
