import './verify.js'
import { version } from '../package.json'
import { setupCounts } from './counts.js'

if (__COUNTER_URL__) setupCounts(__COUNTER_URL__, version)

const model = document.querySelector('#stack')
const simulation = document.querySelector('#simulation')
const button = document.querySelector('.demo')
const action = button.querySelector('span')
const status = document.querySelector('#status')
const announcement = document.querySelector('#announcement')
const reduced = window.matchMedia('(prefers-reduced-motion: reduce)')
const recordings = Array.from(document.querySelectorAll('dialog.recording'))
const meters = Array.from(simulation.querySelectorAll('.meter'), meter => ({
  number: meter.querySelector('strong span'),
  track: meter.querySelector('.track'),
}))

let sculpture
let inView = false
let requested = false
let progress = 0
let target = 0
let frame = 0

// The static image and controls work without Three.js. Load it only once
// the illustration is in view and the browser can use the animation.
function refreshModel() {
  const animate = !recordings.some(dialog => dialog.open) && !reduced.matches && !navigator.connection?.saveData
  if (sculpture) {
    model.classList.toggle('ready', animate)
    sculpture.setVisible(animate && inView)
  }
  if (!inView || !animate || requested) return
  requested = true
  loadModel()
}

async function loadModel() {
  let failed = false
  function fallback() {
    failed = true
    model.classList.remove('ready')
    sculpture = undefined
  }
  try {
    const canvas = model.querySelector('canvas')
    const context = canvas.getContext('webgl2', { alpha: true, antialias: true })
    if (!context) return
    const { mountSculpture } = await import('./sculpture.js')
    const instance = mountSculpture(canvas, fallback, context)
    if (failed) return
    sculpture = instance
    sculpture.setProgress(progress)
    refreshModel()
  } catch {
    fallback()
  }
}

function render(position) {
  progress = position
  sculpture?.setProgress(position)
  // All three readouts always add up to 30 GB, even when reversing mid-move.
  const total = Math.round(position * 24)
  const free = [6 + total, 12 - Math.ceil(total / 2), 12 - Math.floor(total / 2)]
  meters.forEach(({ number, track }, index) => {
    if (Number(number.textContent) === free[index]) return
    number.textContent = free[index]
    track.style.setProperty('--free', free[index] / 30 * 100 + '%')
  })
}

function finish() {
  frame = 0
  render(target)
  status.textContent = target ? '24 GB moved' : 'Files restored'
  announcement.textContent = target
    ? 'Simulation complete. Main drive has 30 GB free. Each spare holds 12 GB of files.'
    : 'Simulation restored. Main drive has 6 GB free. Each spare has 12 GB free.'
}

function toggleMove() {
  cancelAnimationFrame(frame)
  target = 1 - target
  button.toggleAttribute('data-return', Boolean(target))
  action.textContent = target ? 'Restore' : 'Try a move'
  status.textContent = target ? 'Moving 24 GB…' : 'Restoring…'
  announcement.textContent = ''

  // On small screens keep the illustration and all three readouts together.
  if (simulation.getBoundingClientRect().bottom > window.innerHeight) {
    simulation.scrollIntoView({ block: 'end', behavior: reduced.matches ? 'instant' : 'smooth' })
  }
  if (reduced.matches) return finish()
  const start = performance.now()
  const from = progress
  const duration = 1750 * Math.abs(target - from)
  function step(now) {
    const t = Math.max(0, now - start) / duration
    if (t >= 1 || duration === 0) return finish()
    const eased = t * t * (3 - 2 * t)
    render(from + (target - from) * eased)
    frame = requestAnimationFrame(step)
  }
  frame = requestAnimationFrame(step)
}

button.hidden = false
button.addEventListener('click', toggleMove)

// Estimate two empty members without inspecting any drives. Match the 1 MiB
// parts and 28 bytes of authenticated encryption overhead in pool/blocks.py.
const GB = 1_000_000_000
const block = 1024 * 1024
const overhead = 28
const size = document.querySelector('#size')
const share = document.querySelector('#share')
const destinations = document.querySelector('.destinations')
let requestedShare = share.valueAsNumber
const put = (id, value) => { document.getElementById(id).textContent = value }
const gb = value => value.toLocaleString('en-US') + ' GB'

function limits(total, local) {
  const bytes = total * GB
  const parts = Math.ceil(bytes / block)
  const encrypted = bytes + parts * overhead
  if (local * 2 === total) {
    // One drive can receive the odd block, even when the requested split is even.
    const cap = Math.ceil(Math.ceil(parts / 2) * (block + overhead) / GB)
    return [cap, cap]
  }
  const smaller = Math.min(local, total - local)
  const fullParts = Math.floor(smaller * GB / (block + overhead))
  const larger = Math.ceil((encrypted - fullParts * (block + overhead)) / GB)
  return local === smaller ? [smaller, larger] : [larger, smaller]
}

function updateShare() {
  const valid = size.value !== '' && size.validity.valid
  size.setAttribute('aria-invalid', String(!valid))
  document.querySelector('#size-error').hidden = valid
  const total = valid ? size.valueAsNumber : Number(share.max) + 1
  const wifi = destinations.querySelector(':checked').value === 'wifi'
  const name = wifi ? 'Wi-Fi computer' : 'USB drive'
  share.max = String(total - 1)
  share.disabled = !valid || total === 2
  const local = Math.min(requestedShare, total - 1)
  share.value = String(local)
  const other = total - local
  const [localLimit, otherLimit] = limits(total, local)
  put('laptop', gb(local))
  put('external-drive', gb(other))
  put('destination-name', name)
  put('laptop-limit', gb(localLimit) + ' limit')
  put('other-limit', gb(otherLimit) + ' limit')
  put('example-size', gb(total))
  put('example-local', gb(local) + ' on your laptop')
  put('example-remote', gb(other) + (wifi ? ' on a second computer' : ' on a USB drive'))
  put('example-connection', wifi
    ? 'Keep both computers awake on the same private network.'
    : 'Keep the USB drive connected while using the file.')
  put('local-cap', gb(localLimit))
  for (const id of ['host-cap', 'wifi-cap', 'usb-cap']) put(id, gb(otherLimit))
  for (const step of document.querySelectorAll('.wifi-step')) step.hidden = !wifi
  document.querySelector('#usb-step').hidden = wifi
  put('split-tip', 'For a ' + gb(total) + ' file, set the laptop limit to ' + gb(localLimit) +
    ' and the ' + name + ' limit to ' + gb(otherLimit) + '.' +
    (wifi ? ' Use the same ' + gb(otherLimit) + ' limit when sharing the folder.' : ''))
  share.parentElement.style.setProperty('--share', local / total * 100 + '%')
  share.parentElement.style.setProperty('--unit', 100 / total + '%')
  share.setAttribute('aria-valuetext', gb(local) + ' on the laptop and ' + gb(other) + ' on the ' + name +
    '. Suggested limits of ' + gb(localLimit) + ' and ' + gb(otherLimit) + '.')
}
document.querySelector('.preview-link').hidden = false
size.parentElement.hidden = false
destinations.hidden = false
share.hidden = false
document.querySelector('#split-help').hidden = false
size.addEventListener('input', updateShare)
destinations.addEventListener('change', updateShare)
share.addEventListener('input', () => {
  requestedShare = share.valueAsNumber
  updateShare()
})
updateShare()

function showRecording(recording) {
  if (recording.open) return
  const video = recording.querySelector('video')
  recording.querySelector('[role="status"]').hidden = true
  recording.showModal()
  refreshModel()
  // Attaching the source only here keeps the MP4 out of normal page loads.
  video.src = recording.querySelector('a').href
  if (!reduced.matches) {
    // Native controls remain available if the browser requires another gesture.
    video.play().catch(() => {})
  }
}

function followFragment() {
  const selected = recordings.find(dialog => location.hash === '#' + dialog.id)
  for (const dialog of recordings) {
    if (dialog !== selected && dialog.open) dialog.close()
  }
  if (selected) showRecording(selected)
}

for (const recording of recordings) {
  const watch = document.querySelector('.watch[aria-controls="' + recording.id + '"]')
  const video = recording.querySelector('video')
  watch.hidden = false
  watch.addEventListener('click', () => showRecording(recording))
  recording.querySelector('button').addEventListener('click', () => recording.close())
  video.addEventListener('error', () => { recording.querySelector('[role="status"]').hidden = false })
  recording.addEventListener('close', () => {
    if (recording.open) return
    video.pause()
    video.removeAttribute('src')
    video.load()
    if (location.hash === '#' + recording.id) {
      history.replaceState(history.state, '', location.pathname + location.search)
    }
    refreshModel()
  })
}
window.addEventListener('hashchange', followFragment)
followFragment()

reduced.addEventListener('change', () => {
  refreshModel()
  if (reduced.matches) {
    for (const dialog of recordings) if (dialog.open) dialog.querySelector('video').pause()
  }
  if (reduced.matches && frame) {
    cancelAnimationFrame(frame)
    finish()
  }
})
new IntersectionObserver(([entry]) => {
  inView = entry.isIntersecting
  refreshModel()
}).observe(model)
