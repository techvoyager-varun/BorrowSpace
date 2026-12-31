const preference = 'borrowspace:counts:consent'
const daily = 'borrowspace:counts:day'
const packages = {
  setup: 'windows-x64-setup.exe',
  portable: 'windows-x64.zip',
  mac: 'macos-universal2.zip',
  linux: 'linux-x64.tar.gz',
}
const sources = ['direct', 'github', 'x', 'reddit', 'linkedin', 'search', 'other']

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
    location.pathname === '/BorrowSpace/'
}

function blocked() {
  return navigator.webdriver || navigator.globalPrivacyControl ||
    [navigator.doNotTrack, navigator.msDoNotTrack, window.doNotTrack].some(value => /^(1|yes)$/i.test(value))
}

// The first package click can also count the visit. Store just one UTC day's
// categories on this device. Reuse the first source when a visitor comes back.
function nextCount(platform, version) {
  const day = new Date().toISOString().slice(0, 10)
  const previous = JSON.parse(localStorage.getItem(daily))
  const firstVisit = previous?.day !== day
  const state = firstVisit ? { day, source: sourceBucket(document.referrer), platforms: [] } : previous
  const { source, platforms } = state
  if (!sources.includes(source) || !Array.isArray(platforms) ||
      !platforms.every(name => typeof name === 'string' && Object.hasOwn(packages, name))) return
  const download = platform !== 'none'
  if (download ? platforms.includes(platform) : !firstVisit) return
  const firstDownload = download && platforms.length === 0
  if (download) platforms.push(platform)
  localStorage.setItem(daily, JSON.stringify({ day, source, platforms }))
  return { event: download ? 'download' : 'visit', source, platform, version, firstVisit, firstDownload }
}

export function setupCounts(endpoint, version) {
  if (!endpoint || !published() || navigator.webdriver) return
  const release = 'https://github.com/techvoyager-varun/BorrowSpace/releases/download/v' +
    version + '/BorrowSpace-' + version + '-'
  const panel = document.querySelector('#counts')
  const toggle = panel.querySelector('button')
  const status = panel.querySelector('[role=status]')
  let enabled = false

  function display(on, message = '') {
    enabled = on
    toggle.setAttribute('aria-checked', String(on))
    toggle.textContent = on ? 'On' : 'Off'
    status.textContent = message
  }

  function unavailable() {
    toggle.disabled = true
    display(false, 'Counts are off. This browser could not save your preference.')
  }

  function choose(on) {
    // An explicit opt-out can revoke prior consent even with DNT or GPC on.
    if (!published() || (blocked() && on)) return
    try {
      localStorage.setItem(preference, on ? 'on' : 'off')
      if (!on) localStorage.removeItem(daily)
      display(on)
    } catch {
      // Revocation still takes effect if the browser rejects new writes.
      if (!on) {
        try { localStorage.removeItem(preference) } catch {}
      }
      unavailable()
    }
  }

  function sync() {
    if (!published() || toggle.disabled) return
    try {
      if (location.hash === '#exclude-me') {
        choose(false)
        if (toggle.disabled) return
        // Consume the command so this tab cannot undo a later explicit opt-in.
        history.replaceState(history.state, '', location.pathname + location.search)
        display(false, 'This browser is excluded until you turn counts on.')
      } else if (!blocked()) {
        display(localStorage.getItem(preference) === 'on')
      }
    } catch {
      unavailable()
    }
  }

  function record(platform) {
    // Recheck consent inside the lock in case another tab opted out.
    if (!enabled || blocked() || !published() || location.hash === '#exclude-me') return
    let data
    try {
      if (localStorage.getItem(preference) !== 'on') return
      data = nextCount(platform, version)
    } catch {
      unavailable()
      return
    }
    if (!data) return
    // Never wait for a response, retry, or hold up a real download.
    fetch(endpoint, {
      method: 'POST', mode: 'cors', credentials: 'omit', referrerPolicy: 'no-referrer',
      keepalive: true, redirect: 'error', headers: { 'Content-Type': 'text/plain;charset=UTF-8' },
      body: JSON.stringify(data),
    }).catch(() => {})
  }

  function engage(event) {
    if (!enabled || blocked() || !published() || !event.isTrusted || event.defaultPrevented ||
        document.visibilityState !== 'visible' || !(event.target instanceof Element) ||
        event.button !== (event.type === 'click' ? 0 : 1) ||
        event.target.closest('#counts, #counts-info, #verify')) return
    const link = event.target.closest('a')
    let platform = 'none'
    if (link?.matches('.download, .packages a')) {
      platform = Object.keys(packages).find(key => link.getAttribute('href') === release + packages[key])
      if (!platform) return
    } else if (event.type === 'auxclick') return
    if (navigator.locks) {
      navigator.locks.request(daily, () => record(platform)).catch(() => {})
    } else {
      record(platform)
    }
  }

  window.addEventListener('hashchange', () => { if (location.hash === '#exclude-me') sync() })
  sync()
  if (blocked()) return
  toggle.addEventListener('click', event => {
    if (event.isTrusted) choose(!enabled)
  })
  window.addEventListener('storage', event => {
    if (event.key === preference || event.key === null) sync()
  })
  window.addEventListener('pageshow', event => { if (event.persisted) sync() })
  document.addEventListener('click', engage)
  document.addEventListener('auxclick', engage)
  panel.hidden = false
  document.querySelector('#counts-info').hidden = false
}
