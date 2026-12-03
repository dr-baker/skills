import { build } from 'esbuild'
import { execFileSync } from 'node:child_process'
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { gzipSync } from 'node:zlib'

const reports = JSON.parse(await readFile('reports.json', 'utf8'))
const requested = process.argv.slice(2)
const names = requested.length ? requested : Object.keys(reports)
for (const name of names) {
  if (!Object.hasOwn(reports, name) || !/^[a-zA-Z0-9_-]+$/.test(name)) throw Error('Unknown report: ' + name)
}
const tmp = await mkdtemp(join(tmpdir(), 'dashboard-style-'))
try {
  const stylesheet = join(tmp, 'style.css')
  const cliManifest = new URL(import.meta.resolve('@tailwindcss/cli/package.json'))
  const {bin} = JSON.parse(await readFile(cliManifest, 'utf8'))
  execFileSync(process.execPath, [fileURLToPath(new URL(bin.tailwindcss, cliManifest)), '-i', 'src/theme.css', '-o', stylesheet, '--minify'])
  const css = await readFile(stylesheet, 'utf8')
  const license = await readFile('src/ui/LICENSE.md', 'utf8')
  await mkdir('dist', {recursive: true})
  for (const name of names) {
    const {entry, title} = reports[name]
    const {outputFiles} = await build({entryPoints: [entry], bundle: true, write: false,
      platform: 'browser', target: 'es2022', format: 'iife', jsx: 'automatic', minify: true,
      legalComments: 'inline', define: {'process.env.NODE_ENV': '"production"'},
      loader: {'.csv': 'text', '.svg': 'dataurl', '.png': 'dataurl', '.woff2': 'dataurl'}})
    if (outputFiles.length !== 1) throw Error('Put report styles in src/theme.css and embed local assets before export.')
    const safeTitle = title.replaceAll('&','&amp;').replaceAll('<','&lt;')
    const js = outputFiles[0].text.replace(/<\/script/gi, '<\\/script')
    const html = '<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+safeTitle+'</title><style>'+css.replace(/<\/style/gi, '<\\/style')+'</style></head><body><div id="root"></div><!-- '+license+' -->\n<script>'+js+'</script></body></html>'
    await writeFile(join('dist', name+'.html'), html)
    console.log(name+'.html', (gzipSync(html).length/1000).toFixed(1), 'KB gzip')
  }
} finally {
  await rm(tmp, {recursive: true, force: true})
}
