import fs from 'node:fs'
import path from 'node:path'

const root = path.resolve('public/assets')
const sourceRoot = path.resolve('src')
const exact = new Set()
function walk(dir, visit) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const file = path.join(dir, entry.name)
    if (entry.isDirectory()) walk(file, visit)
    else visit(file)
  }
}
walk(root, file => exact.add(path.relative(root, file).replaceAll(path.sep, '/')))

const missing = new Set()
walk(sourceRoot, file => {
  if (!/\.(tsx?|css)$/.test(file)) return
  const source = fs.readFileSync(file, 'utf8')
  const patterns = [
    /\basset\(\s*['"]([^'"]+)['"]/g,
    /['"]\/?assets\/([^'"]+)['"]/g,
  ]
  for (const pattern of patterns) {
    for (const match of source.matchAll(pattern)) {
      if (source[match.index + match[0].length] === '+') continue
      const relative = match[1].replace(/^\//, '').replace(/^assets\//, '')
      if (relative.includes('${') || relative.includes('+')) continue
      if (!exact.has(relative)) missing.add(`${path.relative(sourceRoot, file)} -> ${relative}`)
    }
  }
})

if (missing.size) {
  console.error('Static asset references missing or mismatched in case:')
  for (const item of missing) console.error(`- ${item}`)
  process.exit(1)
}
console.log(`Checked ${exact.size} static assets for case-sensitive path matches.`)
