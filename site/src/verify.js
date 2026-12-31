import { version } from '../package.json'

// Pages embeds checksums only after verifying the actual release downloads.
// A local preview without a release manifest keeps this optional control hidden.
const panel = document.querySelector('#verify')
const hashes = panel.dataset.hashes.split(',')
const release = 'https://github.com/techvoyager-varun/BorrowSpace/releases/download/v' + version + '/'
const links = Array.from(document.querySelectorAll('.packages a'), a => a.href).sort()
const names = ['linux-x64.tar.gz', 'macos-universal2.zip', 'windows-x64-setup.exe', 'windows-x64.zip']
  .map(suffix => 'BorrowSpace-' + version + '-' + suffix)

// Only pair checksums with the exact downloads in the release manifest's order.
if (crypto.subtle && links.length === names.length && names.every((name, i) => links[i] === release + name) &&
    hashes.length === names.length &&
    hashes.every(value => /^[a-f0-9]{64}$/.test(value))) {
  const button = panel.querySelector('button')
  const input = panel.querySelector('input')
  const result = panel.querySelector('output')
  function show(state, text) {
    result.dataset.result = state
    result.textContent = text
  }
  button.addEventListener('click', () => {
    show('', '')
    input.click()
  })
  input.addEventListener('change', async () => {
    const file = input.files[0]
    input.value = ''
    if (!file) return
    const index = names.indexOf(file.name)
    // Reject unrelated files before reading anything. Bound the one-shot digest.
    if (index < 0 || file.size > 256 * 1024 * 1024) {
      show('error', 'Choose an original download from the list above with its exact filename.')
      return
    }
    button.disabled = true
    input.disabled = true
    show('busy', 'Checking the SHA-256 checksum…')
    try {
      const digest = await crypto.subtle.digest('SHA-256', await file.arrayBuffer())
      const actual = Array.from(new Uint8Array(digest), x => x.toString(16).padStart(2, '0')).join('')
      if (actual === hashes[index]) {
        show('match', 'Checksum matches ' + names[index] + '. This checks file contents only.')
      } else {
        show('error', 'Checksum mismatch. Do not open this file. Download it again from the list above.')
      }
    } catch {
      show('error', 'Could not read this file. Let the download finish and try again.')
    } finally {
      input.disabled = false
      button.disabled = false
    }
  })
  panel.hidden = false
}
