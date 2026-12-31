import { verifyRelease } from './check-packages.mjs'

// Pinned in the desktop app too. Never accept a key from the download directory.
const publicKey = Buffer.from('7ad58fc22d9d685ce78c30737291d6c218fc3e95dccd86b37b4500f269e17eb9', 'hex')

try {
  if (process.argv.length !== 4) {
    throw new Error('Usage: node scripts/verify-release.mjs DOWNLOAD_DIRECTORY dist/index.html')
  }
  await verifyRelease(process.argv[2], process.argv[3], publicKey)
} catch (error) {
  console.error(error.message)
  process.exitCode = 1
}
