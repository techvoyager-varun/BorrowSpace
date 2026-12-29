import { createHash } from 'node:crypto'
import { createReadStream } from 'node:fs'
import { readFile, readdir, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import pkg from '../package.json' with { type: 'json' }

const marker = Buffer.from('BORROWSPACE_RELEASE_HASHES')
const manifest = 'SHA256SUMS.txt'
const files = [
  'linux-x64.tar.gz',
  'macos-universal2.zip',
  'windows-x64-setup.exe',
  'windows-x64.zip',
].map(suffix => `BorrowSpace-${pkg.version}-${suffix}`)

async function verifyRelease(directory, index) {
  const expected = new Set([...files, manifest])
  const entries = await readdir(directory, { withFileTypes: true })
  if (entries.length !== expected.size ||
      entries.some(entry => !entry.isFile() || !expected.has(entry.name))) {
    throw new Error(`Expected exactly the four Borrow Space ${pkg.version} downloads and ${manifest}`)
  }

  const hashes = []
  for (const name of files) {
    const hash = createHash('sha256')
    const stream = createReadStream(join(directory, name))
    for await (const chunk of stream) hash.update(chunk)
    if (!stream.bytesRead) throw new Error(`Empty release file: ${name}`)
    hashes.push(hash.digest('hex'))
  }
  const records = files.map((name, i) => `${hashes[i]}  ${name}\n`).join('')
  const actual = await readFile(join(directory, manifest))
  if (!actual.equals(Buffer.from(records, 'ascii'))) {
    throw new Error(`${manifest} must match all four downloads exactly in filename order`)
  }

  // Work with bytes so the only change to the Vite output is the marker itself.
  const html = await readFile(index)
  const offset = html.indexOf(marker)
  if (offset < 0 || offset !== html.lastIndexOf(marker)) {
    throw new Error(`Expected exactly one ${marker} marker in the built HTML`)
  }
  await writeFile(index, Buffer.concat([
    html.subarray(0, offset),
    Buffer.from(hashes.join(','), 'ascii'),
    html.subarray(offset + marker.length),
  ]))
  console.log(`Verified ${files.length} downloads for Borrow Space ${pkg.version}`)
}

try {
  if (process.argv.length !== 4) {
    throw new Error('Usage: node scripts/verify-release.mjs DOWNLOAD_DIRECTORY dist/index.html')
  }
  await verifyRelease(process.argv[2], process.argv[3])
} catch (error) {
  console.error(error.message)
  process.exitCode = 1
}
