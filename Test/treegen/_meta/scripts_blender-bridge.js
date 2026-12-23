import { build } from 'esbuild'
import { readFileSync, writeFileSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
const out = 'dist/blender/'
await build({
  entryPoints: ['scripts/ptt.js'],
  outfile: out + 'generator.cjs',
  bundle: true,
  platform: 'node',
  target: 'node20',
  minify: true,
})
execFileSync(process.execPath, [out + 'generator.cjs', '--catalog', out + 'species.json'])
writeFileSync(
  out + 'NOTICE.txt',
  ['LICENSE', 'node_modules/three/LICENSE', 'node_modules/fflate/LICENSE']
    .map((path) => readFileSync(path, 'utf8'))
    .join('\n'),
)
