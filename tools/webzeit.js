// Ladezeiten der Webseite in Chromium (aufgerufen von tools/pruefung.py).
// Computer: Seite oeffnen, Postergrafik (poster.svg) laden und fertig zeichnen.
// Handy: Seite oeffnen bis "load", Posterbild (poster_m.webp) fertig dekodiert.
const { chromium, devices } = require('playwright');
const url = process.argv[2];
async function median(f) { const r = []; for (let i = 0; i < 3; i++) r.push(await f()); r.sort((a, b) => a - b); return r[1]; }
(async () => {
  const b = await chromium.launch();
  const comp = await median(async () => {
    const ctx = await b.newContext({ viewport: { width: 1440, height: 900 } }); const p = await ctx.newPage();
    const t = Date.now();
    await p.goto(url, { waitUntil: 'load', timeout: 120000 });
    await p.evaluate(async () => { const i = document.querySelector('.pcanvas img'); i.loading = 'eager'; await i.decode(); });
    await p.screenshot({ timeout: 120000 });
    const d = Date.now() - t; await ctx.close(); return d;
  });
  const handy = await median(async () => {
    const ctx = await b.newContext({ ...devices['Pixel 7'] }); const p = await ctx.newPage();
    const t = Date.now();
    await p.goto(url, { waitUntil: 'load', timeout: 120000 });
    await p.evaluate(async () => { const i = document.querySelector('.pcanvas img'); i.loading = 'eager'; await i.decode(); });
    const d = Date.now() - t; await ctx.close(); return d;
  });
  await b.close();
  console.log(JSON.stringify({ web_computer_ms: comp, web_handy_ms: handy }));
})().catch(e => { console.error(String(e)); process.exit(1); });
