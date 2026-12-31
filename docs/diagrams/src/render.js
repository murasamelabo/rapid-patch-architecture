// SVG を PNG にする。使い方は ../README.md を参照。
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const fonts = process.argv[2], dir = path.resolve(__dirname, '..');
(async () => {
  const b = await chromium.launch();
  const only = process.argv.slice(3);
  const names = fs.readdirSync(dir).filter(f => f.endsWith('.svg')).map(f => f.slice(0, -4));
  for (const n of only.length ? only : names) {
    const svg = fs.readFileSync(path.join(dir, n + '.svg'), 'utf8');
    const [, w, h] = svg.match(/width="(\d+)" height="(\d+)"/);
    const p = await b.newPage({ viewport: { width: +w, height: +h }, deviceScaleFactor: 2 });
    const face = [['400', '400Regular/NotoSansJP_400Regular'], ['700', '700Bold/NotoSansJP_700Bold']].map(([k, f]) =>
      `@font-face{font-family:'Noto Sans JP';font-weight:${k};src:url(data:font/ttf;base64,${fs.readFileSync(path.join(fonts, f + '.ttf')).toString('base64')})}`).join('');
    await p.setContent(`<style>${face}body{margin:0}svg{display:block}</style>${svg}`);
    await p.evaluate(() => document.fonts.ready);
    await p.screenshot({ path: path.join(dir, n + '.png') });
    await p.close();
  }
  await b.close();
})();
