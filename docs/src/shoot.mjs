// node shoot.mjs   draws the explanation pictures in docs/ from the pages in docs/src
import { createRequire } from 'module'; import path from 'path'; import os from 'os'
const { chromium } = createRequire(path.join(process.env.FAST3D_TOOLS || os.homedir() + '/.cache/fast-3d-animation', 'x.js'))('playwright-core'), here = import.meta.dirname
const b = await chromium.launch({ channel: 'chrome' }), p = await b.newPage({ viewport: { width: 1600, height: 100 } })
for (const n of process.argv.slice(2)) { await p.goto('file://' + path.join(here, n + '.html')); await p.waitForTimeout(300); await p.screenshot({ path: path.join(here, '..', n + '.png'), fullPage: true }) }
await b.close()
