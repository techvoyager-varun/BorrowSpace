import './verify.js'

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

// This illustration is an estimate. It never reads the visitor's storage.
const share = document.querySelector('#share')
const laptop = document.querySelector('#laptop')
const external = document.querySelector('#external-drive')
const tip = document.querySelector('#split-tip')
function updateShare() {
  const gb = share.valueAsNumber
  laptop.textContent = gb + ' GB'
  external.textContent = (20 - gb) + ' GB'
  const [smaller, larger] = gb < 10 ? ['laptop', 'external drive'] : ['external drive', 'laptop']
  tip.textContent = gb === 10
    ? 'For an even split, allow a little over 10 GB on each drive.'
    : 'For this example, set the ' + smaller + ' limit to ' + Math.min(gb, 20 - gb) +
      ' GB and allow a little over ' + Math.max(gb, 20 - gb) + ' GB on the ' + larger + '.'
  share.parentElement.style.setProperty('--share', gb * 5 + '%')
  share.setAttribute('aria-valuetext', gb + ' GB on the laptop and ' + (20 - gb) + ' GB on the external drive')
}
share.hidden = false
document.querySelector('#split-help').hidden = false
share.addEventListener('input', updateShare)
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
