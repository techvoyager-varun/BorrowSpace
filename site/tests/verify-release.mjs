import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { createHash, generateKeyPairSync, sign } from 'node:crypto'
import { mkdir, mkdtemp, readFile, rename, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'
import { fileURLToPath } from 'node:url'
import pkg from '../package.json' with { type: 'json' }
import { verifyRelease } from '../scripts/check-packages.mjs'

const script = fileURLToPath(new URL('../scripts/verify-release.mjs', import.meta.url))
const marker = 'BORROWSPACE_RELEASE_HASHES'
const html = `<!doctype html>\r\n<title>Borrow Space — 共有</title>\r\n<meta content="${marker}">\n`
const names = [
  'windows-x64.zip', 'linux-x64.tar.gz', 'windows-x64-setup.exe', 'macos-universal2.zip',
].map(suffix => `BorrowSpace-${pkg.version}-${suffix}`).sort()

async function fixture(t) {
  const root = await mkdtemp(join(tmpdir(), 'bs-'))
  t.after(() => rm(root, { recursive: true, force: true }))
  const dir = join(root, 'download files')
  const index = join(root, 'index.html')
  const sums = join(dir, 'SHA256SUMS.txt')
  await mkdir(dir)
  await writeFile(index, html)
  const hashes = []
  for (const [i, name] of names.entries()) {
    const bytes = Buffer.alloc(256 * 1024 + i, 0xf0 + i)
    await writeFile(join(dir, name), bytes)
    hashes.push(createHash('sha256').update(bytes).digest('hex'))
  }
  const records = names.map((name, i) => `${hashes[i]}  ${name}\n`)
  const { publicKey, privateKey } = generateKeyPairSync('ed25519')
  const key = Buffer.from(publicKey.export({ format: 'jwk' }).x, 'base64url')
  const sig = sums + '.sig'
  async function publish(text) {
    await writeFile(sums, text)
    await writeFile(sig, sign(null, Buffer.from(text), privateKey))
  }
  await publish(records.join(''))
  const run = () => verifyRelease(dir, index, key)
  return { dir, index, sums, sig, hashes, records, run, publish }
}

async function rejectsWithoutEditing(f) {
  const before = await readFile(f.index)
  await assert.rejects(f.run)
  assert.deepEqual(await readFile(f.index), before)
}

test('injects only four verified hashes in Linux, Mac, Setup, portable ZIP order', async t => {
  const f = await fixture(t)
  await f.run()
  const expected = html.replace(marker, f.hashes.join(','))
  assert.deepEqual(await readFile(f.index), Buffer.from(expected))
  assert.equal(await readFile(f.sums, 'utf8'), f.records.join(''))
  await rejectsWithoutEditing(f)
})

test('the Pages entrypoint rejects a correctly hashed release signed by a different key', async t => {
  const f = await fixture(t)
  const result = spawnSync(process.execPath, [script, f.dir, f.index], {
    encoding: 'utf8', windowsHide: true, timeout: 15_000,
  })
  assert.equal(result.status, 1, result.error?.message ?? result.stderr)
  assert.match(result.stderr, /signature did not match/)
  assert.equal(await readFile(f.index, 'utf8'), html)
})

for (const name of names) {
  test(`a changed byte in ${name} stops injection`, async t => {
    const f = await fixture(t)
    const file = join(f.dir, name)
    const bytes = await readFile(file)
    bytes[bytes.length - 1] ^= 1
    await writeFile(file, bytes)
    await rejectsWithoutEditing(f)
  })
}

const invalidRecords = {
  'out of order': rows => [...rows].reverse().join(''),
  'duplicate record': rows => rows.join('') + rows[0],
  'missing record': rows => rows.slice(1).join(''),
  'one space': rows => rows.join('').replace('  ', ' '),
  'CRLF': rows => rows.join('').replaceAll('\n', '\r\n'),
  'missing final newline': rows => rows.join('').trimEnd(),
  'uppercase digest': rows => rows.join('').replace(/^[a-f0-9]{64}/, s => s.toUpperCase()),
  'wrong filename': rows => rows.join('').replace('setup.exe', 'installer.exe'),
}
for (const [label, change] of Object.entries(invalidRecords)) {
  test(`rejects checksum file with ${label}`, async t => {
    const f = await fixture(t)
    await f.publish(change(f.records))
    await rejectsWithoutEditing(f)
  })
}

for (const [label, change] of Object.entries({
  'missing download': f => rm(join(f.dir, names[0])),
  'extra file': f => writeFile(join(f.dir, 'unused.zip'), 'extra'),
  'wrong version': f => rename(join(f.dir, names[1]), join(f.dir, 'BorrowSpace-old-mac.zip')),
  'missing manifest': f => rm(f.sums),
  'missing signature': f => rm(f.sig),
  'truncated signature': f => writeFile(f.sig, Buffer.alloc(63)),
  'incorrect signature': f => writeFile(f.sig, Buffer.alloc(64)),
  'modified manifest': f => writeFile(f.sums, f.records.join('') + '\n'),
  'missing marker': f => writeFile(f.index, html.replace(marker, '')),
  'duplicate marker': f => writeFile(f.index, html + marker),
})) {
  test(`rejects ${label} without touching the page`, async t => {
    const f = await fixture(t)
    await change(f)
    await rejectsWithoutEditing(f)
  })
}
