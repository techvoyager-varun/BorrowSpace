const preference = 'borrowspace:counts:consent'
const daily = 'borrowspace:counts:day'
const packages = {
  setup: 'windows-x64-setup.exe',
  portable: 'windows-x64.zip',
  mac: 'macos-universal2.zip',
  linux: 'linux-x64.tar.gz',
}

export function sourceBucket(referrer) {
  if (!referrer) return 'direct'
  try {
    const { protocol, hostname } = new URL(referrer)
    if (protocol !== 'https:' && protocol !== 'http:') return 'other'
    const matches = domain => hostname === domain || hostname.endsWith('.' + domain)
    if (matches('github.com')) return 'github'
    if (['x.com', 'twitter.com', 't.co'].some(matches)) return 'x'
    if (['reddit.com', 'redd.it'].some(matches)) return 'reddit'
    if (['linkedin.com', 'lnkd.in'].some(matches)) return 'linkedin'
    if (['bing.com', 'duckduckgo.com', 'search.yahoo.com', 'search.brave.com'].some(matches) ||
        /^(www\.)?google\.(com|[a-z]{2}|co\.[a-z]{2}|com\.[a-z]{2})$/.test(hostname)) return 'search'
  } catch {
    // Never send or store the referrer itself, including malformed addresses.
  }
  return 'other'
}

function published() {
  return window.top === window && location.origin === 'https://techvoyager-varun.github.io' &&
    ['/BorrowSpace/', '/BorrowSpace/index.html'].includes(location.pathname)
}

const automated = /bot|crawler|spider|headless|lighthouse|webdriver|selenium|playwright|puppeteer|phantomjs|facebookexternalhit|preview/i
function blocked() {
  return navigator.webdriver || automated.test(navigator.userAgent) || navigator.globalPrivacyControl ||
    [navigator.doNotTrack, navigator.msDoNotTrack, window.doNotTrack].some(value => /^(1|yes)$/i.test(value))
}

function visible() {
  return !document.prerendering && document.visibilityState === 'visible'
}

// This record never contains an ID or URL. Keep only today's date and
// package flags, accepting old records that also included a source bucket.
function nextCount(platform, version, day) {
  const prior = localStorage.getItem(daily)
  const previous = JSON.parse(prior)
  const firstVisit = previous?.day !== day
  const platforms = firstVisit ? [] : previous.platforms
  if (!Array.isArray(platforms) ||
      !platforms.every(name => typeof name === 'string' && Object.hasOwn(packages, name))) return
  const download = platform !== 'none'
  if (download ? platforms.includes(platform) : !firstVisit) return
  const firstDownload = download && platforms.length === 0
  if (download) platforms.push(platform)
  // Already-open legacy tabs require a source field, but the Worker only
  // attributes the first visit. Never retain a visitor's referral locally.
  const saved = JSON.stringify(localStorage.getItem(preference) === 'on'
    ? { day, platforms, source: 'direct' } : { day, platforms })
  localStorage.setItem(daily, saved)
  const source = firstVisit ? sourceBucket(document.referrer) : 'direct'
  const payload = { event: download ? 'download' : 'visit', source, platform, version, firstVisit, firstDownload }
  return { payload, prior, saved }
}

export function setupCounts(endpoint, version) {
  if (!endpoint || !published() || navigator.webdriver) return
  const release = 'https://github.com/techvoyager-varun/BorrowSpace/releases/download/v' +
    version + '/BorrowSpace-' + version + '-'
  const panel = document.querySelector('#counts')
  const toggle = panel.querySelector('button')
  const status = panel.querySelector('[role=status]')
  let enabled = false
  let seenDay = ''
  const today = () => new Date().toISOString().slice(0, 10)

  function display(on, message = '') {
    enabled = on
    toggle.textContent = on ? 'Exclude this browser' : 'Allow counts again'
    status.textContent = message || (on ? '' : 'This browser is excluded from website counts.')
  }

  function unavailable() {
    toggle.disabled = true
    display(false, 'Counts are off. This browser could not save a local preference.')
  }

  function allowed() {
    const choice = localStorage.getItem(preference)
    return choice === null || choice === 'on'
  }

  async function choose(on) {
    if (!published() || (on && blocked())) return
    if (!on) enabled = false
    const save = () => {
      localStorage.setItem(preference, on ? 'on' : 'off')
      if (!on) localStorage.removeItem(daily)
      display(on, on ? 'Counting resumes on the next visit or package click.' : '')
    }
    try {
      if (navigator.locks) await navigator.locks.request(preference, save)
      else save()
    } catch {
      // A failed write must never cause the current page to start counting.
      unavailable()
    }
  }

  function sync() {
    if (!published() || toggle.disabled) return
    if (location.hash === '#exclude-me') {
      // Process this personal link before any visit, even under GPC or DNT.
      seenDay = today()
      choose(false).then(() => {
        if (!toggle.disabled && location.hash === '#exclude-me') {
          history.replaceState(history.state, '', location.pathname + location.search)
        }
      })
    } else if (!blocked()) {
      try { display(allowed()) } catch { unavailable() }
    }
  }

  function begin(platform, day) {
    // A queued request must still respect opt-outs in another tab.
    if (!enabled || blocked() || !published() || location.hash === '#exclude-me') return
    let data
    try {
      if (!allowed() || today() !== day) return
      data = nextCount(platform, version, day)
    } catch {
      unavailable()
      return
    }
    if (!data) return
    // Never hold up the page or the real GitHub link. No credentials or referrer.
    const response = fetch(endpoint, {
      method: 'POST', mode: 'cors', credentials: 'omit', referrerPolicy: 'no-referrer',
      keepalive: true, redirect: 'error', headers: { 'Content-Type': 'text/plain;charset=UTF-8' },
      body: JSON.stringify(data.payload),
    }).catch(() => null) // An interrupted response may already have been counted.
    return { response, data }
  }

  async function record(platform, day) {
    // Serialize daily writes until their outcome is known. The much shorter
    // preference lock only covers storage and dispatch, so excluding a browser
    // never has to wait for the network.
    const pending = await navigator.locks.request(preference, () => begin(platform, day))
    if (!pending) return
    let timer
    try {
      const timeout = new Promise(resolve => { timer = setTimeout(() => resolve(null), 5000) })
      const result = await Promise.race([pending.response, timeout])
      if (!result || result.ok) return
      await navigator.locks.request(preference, () => {
        const { prior, saved } = pending.data
        if (blocked() || !enabled || !allowed() || localStorage.getItem(daily) !== saved) return
        if (prior === null) localStorage.removeItem(daily)
        else localStorage.setItem(daily, prior)
      })
    } finally {
      clearTimeout(timer)
    }
  }

  function queue(platform) {
    if (!enabled || !visible() || blocked()) return
    // Skip browsers that cannot coordinate tabs, rather than double count.
    const day = today()
    navigator.locks?.request(daily, () => record(platform, day)).catch(() => {})
  }

  function visit() {
    if (!visible() || seenDay === today()) return
    seenDay = today()
    queue('none')
  }

  function download(event) {
    if (!event.isTrusted || event.defaultPrevented || !(event.target instanceof Element) ||
        event.button !== (event.type === 'click' ? 0 : 1) ||
        event.target.closest('#counts-info, #verify')) return
    const link = event.target.closest('a')
    if (!link?.matches('.download, .packages a')) return
    const platform = Object.keys(packages).find(key => link.getAttribute('href') === release + packages[key])
    if (platform) queue(platform)
  }

  function reveal() {
    panel.closest('details').open = true
    document.querySelector('#counts-info').scrollIntoView({ block: 'center' })
  }
  function fragment() {
    if (location.hash === '#exclude-me') {
      sync()
      if (!blocked()) reveal()
    } else if (['#counts', '#counts-info'].includes(location.hash)) reveal()
  }

  window.addEventListener('hashchange', fragment)
  const showSettings = ['#counts', '#counts-info', '#exclude-me'].includes(location.hash)
  sync()
  panel.hidden = blocked() || !navigator.locks
  if (showSettings) reveal()
  if (panel.hidden) return
  toggle.addEventListener('click', event => {
    if (event.isTrusted) choose(!enabled)
  })
  window.addEventListener('storage', event => {
    if (event.key === preference || event.key === null) sync()
  })
  window.addEventListener('pageshow', event => {
    if (event.persisted) {
      sync()
      seenDay = ''
      visit()
    }
  })
  document.addEventListener('visibilitychange', visit)
  document.addEventListener('prerenderingchange', visit)
  document.addEventListener('click', download)
  document.addEventListener('auxclick', download)
  visit()
}
