// Pages embeds checksums only after verifying the actual release downloads.
// A local preview without a release manifest keeps this optional control hidden.
const panel = document.querySelector('#verify')
const hashes = panel.dataset.hashes.split(',')
const names = Array.from(document.querySelectorAll('.packages a'), a => a.href.split('/').pop()).sort()

if (crypto.subtle && names.length === 4 && hashes.length === names.length &&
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
