const { chromium } = require('playwright');
// Neemt de demo-route op als video met ondertitels voor de boer.
// Gebruik: start eerst een verse demo (scripts/start.sh --demo), dan: node scripts/demo-video.js [uitvoermap]
// Vereist Playwright met Chromium. Zet de webm daarna om met ffmpeg (zie demo-video/LEESMIJ.md).
const path = require('path');
const SP = process.argv[2] || path.join(__dirname, '..', 'demo-video'), D = path.join(__dirname, '..', 'data', 'demo');
const U = process.env.APP_URL || 'http://localhost:8000';
const wait = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 780, height: 1688 }, deviceScaleFactor: 1, locale: 'nl-NL', timezoneId: 'Europe/Amsterdam',
    recordVideo: { dir: path.join(SP, 'opname'), size: { width: 780, height: 1688 } } });
  await ctx.addInitScript(() => {
    const css = `#demo-cap{position:fixed;left:8px;right:8px;bottom:78px;z-index:99999;background:rgba(20,30,25,.92);color:#fff;
      font:600 15px/1.35 system-ui,sans-serif;padding:10px 12px;border-radius:10px;box-shadow:0 4px 14px rgba(0,0,0,.3);transition:opacity .3s}
      #demo-cap small{display:block;font-weight:400;font-size:12.5px;opacity:.85;margin-top:3px}
      .demo-tap{position:fixed;width:34px;height:34px;margin:-17px 0 0 -17px;border-radius:50%;background:rgba(255,170,0,.55);
      border:2px solid #f80;z-index:99998;pointer-events:none;animation:dt .6s ease-out forwards}
      @keyframes dt{from{transform:scale(.4);opacity:1}to{transform:scale(1.4);opacity:0}}`;
    addEventListener('DOMContentLoaded', () => { document.documentElement.style.zoom = '2'; const s = document.createElement('style'); s.textContent = css; document.head.append(s); });
    window.__cap = (t, sub) => { let c = document.getElementById('demo-cap'); if (!c) { c = document.createElement('div'); c.id = 'demo-cap'; document.body.append(c); }
      c.style.opacity = t ? 1 : 0; c.innerHTML = t + (sub ? `<small>${sub}</small>` : ''); };
    window.__tap = (x, y) => { const d = document.createElement('div'); d.className = 'demo-tap'; d.style.left = x / 2 + 'px'; d.style.top = y / 2 + 'px'; document.body.append(d); setTimeout(() => d.remove(), 700); };
  });
  const p = await ctx.newPage();
  const errors = []; p.on('pageerror', e => errors.push(e.message)); p.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  const T0 = Date.now();
  const cap = async (t, sub, ms = 3200) => { if (t) console.log('t=' + ((Date.now() - T0) / 1000).toFixed(1) + 's ' + t); await p.evaluate(([a, c]) => window.__cap(a, c), [t, sub || '']); await wait(ms); };
  const tap = async sel => { const l = p.locator(sel).first(); await l.scrollIntoViewIfNeeded(); await wait(400);
    const bb = await l.boundingBox(); await p.evaluate(([x, y]) => window.__tap(x, y), [bb.x + bb.width / 2, bb.y + bb.height / 2]); await wait(350); await l.click(); };
  const scroll = async (px, ms = 1400) => { await p.evaluate(px => window.scrollBy({ top: px, behavior: 'smooth' }), px); await wait(ms); };
  const top = async () => { await p.evaluate(() => window.scrollTo({ top: 0 })); await wait(300); };
  const idle = async () => { for (let i = 0; i < 90; i++) { const t = await (await fetch(U + '/api/graph/status', { headers: { 'X-Gebruiker': 'demo-eigenaar' } })).json(); if (t.pending_jobs === 0) break; await wait(1000); } };

  await p.goto(U + '/#/vandaag'); await p.waitForSelector('text=Gegevensproblemen');
  await cap('Boerderijbrein — demo voor Nelis', 'Proefversie met verzonnen gegevens van ±120 koeien. Nog niet gekoppeld aan uw eigen systemen.', 5000);
  await cap('Zo begint uw dag: het scherm “Vandaag”', 'Bovenaan ziet u of elke bron bijgewerkt is. De melkgegevens ontbreken nog.', 4500);

  // 1 importeren
  await tap('nav >> text=Gegevensbronnen'); await p.waitForSelector('input[type=file]');
  await cap('1. Melkgegevens inlezen', 'U kiest het exportbestand uit uw melksysteem (CSV of Excel). Meer is niet nodig.', 3500);
  await p.setInputFiles('input[type=file]', `${D}/05_melkingen.csv`); await wait(900);
  await tap('button:has-text("Importeren")');
  await cap('Bezig met inlezen…', '', 500);
  await p.waitForSelector('text=Importverslag', { timeout: 60000 });
  await p.locator('text=Importverslag').first().scrollIntoViewIfNeeded(); await wait(400);
  await cap('Wat er is ingelezen', 'Ruim 20.000 melkingen. Dubbele regels tellen niet mee.', 4500);
  await cap('Twijfel? Dan zet de app het apart', 'Bijvoorbeeld stalnummer 999, dat niet bestaat. De app gokt niet welke koe het is.', 5000);
  await idle(); await wait(800);

  // 2 vandaag + dossier
  await top(); await tap('nav >> text=Vandaag'); await p.waitForSelector('text=Waarom zie ik dit?');
  await cap('Nu ziet u wat aandacht vraagt', 'Bovenaan het urgente. Hooguit vijf andere punten, zodat de lijst kort blijft.', 4500);
  await scroll(380, 2200); await top();
  await tap('nav >> text=Koeien'); await p.waitForSelector('input.search');
  await cap('2. Het dossier van een koe', 'Zoek op stalnummer of levensnummer.', 1800);
  await p.locator('input.search').pressSequentially('381', { delay: 250 }); await wait(900);
  await tap('text=Koe 381'); await p.waitForSelector('figure.viz');
  await cap('Koe 381 in één oogopslag', 'Dagen in lactatie, signalen, taken en notities bij elkaar.', 4500);
  await p.locator('figure.viz').first().scrollIntoViewIfNeeded(); await wait(700);
  await cap('Melk per dag', 'De laatste dagen duidelijk lager. Een gestippelde balk is een dag die nog niet compleet is.', 5500);
  await scroll(430, 1600);
  await cap('Ook minder herkauwen', 'Twee aparte meters zien hetzelfde. Daarom is dit urgent. De app stelt geen diagnose: u kijkt zelf.', 6000);
  await scroll(700, 2000);
  await cap('Nummers wisselen? Geen probleem', 'Stalnummer 421 is nu 381. De app weet welk nummer wanneer bij welke koe hoorde.', 5000);

  // 3 groepssignaal
  await top(); await tap('nav >> text=Vandaag'); await p.waitForSelector('text=Groepssignaal voergroep Noord');
  await p.locator('.card:has-text("Groepssignaal voergroep Noord")').first().scrollIntoViewIfNeeded(); await wait(300);
  await cap('3. Meerdere koeien tegelijk', 'In voergroep Noord geven 12 koeien tegelijk minder melk.', 4000);
  await tap('.card:has-text("Groepssignaal voergroep Noord") >> text=Waarom zie ik dit?');
  await p.waitForSelector('table.counts'); await wait(300);
  await cap('Waarom ziet u dit?', '12 van de 40 koeien in Noord geven minder melk, en maar 2 van de 68 elders. Het zit dus in deze groep.', 6500);
  await p.locator('text=Wat te controleren').first().scrollIntoViewIfNeeded(); await wait(300);
  await cap('Wat is er veranderd?', 'Op 20 november kreeg Noord een nieuw rantsoen (nieuwe partij snijmaïs). Dat is een mogelijke oorzaak, geen bewezen oorzaak.', 6500);

  // 4 bewijs
  await tap('text=Controleer gegevens'); await p.waitForSelector('text=Geen aanwijzing gevonden'); await wait(300);
  await cap('4. Klopt de meting zelf wel?', 'Op uw verzoek controleert de app of er melkingen ontbreken. Hier is dat niet zo.', 5000);
  await tap('summary:has-text("Afwijkende vensters")'); await wait(700);
  await p.locator('table.small:has-text("Verschil")').first().scrollIntoViewIfNeeded(); await wait(400);
  await cap('Het bewijs per koe', 'Hoeveel ze normaal gaf, hoeveel de laatste twee dagen, en het verschil.', 5500);

  // 5 taak
  await tap('text=Maak taakvoorstel'); await p.waitForSelector('text=Taak bevestigen'); await wait(300);
  await cap('5. Een taak voor uw medewerker', 'De app stelt een controle voor volgens úw werkinstructie. Er gebeurt niets voordat u bevestigt.', 5500);
  await p.locator('text=Taak bevestigen').first().scrollIntoViewIfNeeded(); await wait(500);
  await p.selectOption('.card:has-text("Taak bevestigen") select', { label: 'Medewerker (demo)' }); await wait(1200);
  await tap('text=Bevestig taak'); await p.waitForSelector('text=Uitkomst vastleggen'); await wait(300);
  await cap('Taak toegewezen', 'Met wie hem doet en wanneer u erop terugkomt.', 3500);

  // 6 uitkomst
  await p.locator('textarea').first().scrollIntoViewIfNeeded();
  await cap('6. Wat bleek er?', 'De medewerker schrijft op wat hij of zij zag.', 1500);
  await p.locator('textarea').first().pressSequentially('Voerhek om 14:00 al leeg; nieuwe partij snijmaïs wordt slecht opgenomen. Voeradviseur gebeld.', { delay: 30 });
  await wait(700); await tap('text=Uitkomst vastleggen en afronden'); await p.waitForSelector('.outcome');
  await p.locator('.outcome').first().scrollIntoViewIfNeeded(); await wait(300);
  await cap('Afgerond en bewaard', 'Over een half jaar weet u nog wat er toen speelde en wat u deed.', 4500);
  await top(); await tap('nav >> text=Vandaag'); await p.waitForSelector('text=Al opgevolgd');
  await p.locator('text=Al opgevolgd').first().scrollIntoViewIfNeeded(); await wait(300);
  await cap('Van de lijst af', 'Een opgevolgd signaal komt niet steeds terug. Het staat onder “Al opgevolgd”.', 5000);

  // 7 tegenvoorbeeld
  await p.locator('.card:has-text("Groepssignaal voergroep Midden")').first().scrollIntoViewIfNeeded(); await wait(300);
  await cap('En als de app zich vergist?', 'Voergroep Midden: alle 34 koeien zouden minder melk geven. Dat is verdacht.', 5000);
  await tap('.card:has-text("Groepssignaal voergroep Midden") >> text=Waarom zie ik dit?');
  await tap('text=Controleer gegevens'); await p.waitForSelector('text=Mogelijk gegevensprobleem');
  await p.locator('text=Mogelijk gegevensprobleem').first().scrollIntoViewIfNeeded(); await wait(300);
  await cap('Waarschijnlijk een meetprobleem, niet de koeien', 'Melkunit B gaf op 26 november veel minder melkingen door. Er mist dus een stuk van de export.', 6000);
  await top(); await tap('nav >> text=Gegevensbronnen'); await p.waitForSelector('input[type=file]');
  await cap('De ontbrekende melkingen alsnog inlezen', '', 2500);
  await p.setInputFiles('input[type=file]', `${D}/09_melkingen_aanvulling.csv`); await wait(700);
  await tap('button:has-text("Importeren")'); await p.waitForSelector('text=Importverslag');
  await p.locator('text=Importverslag').first().scrollIntoViewIfNeeded(); await wait(2000);
  await idle(); await wait(800);
  await top(); await tap('nav >> text=Vandaag'); await p.waitForSelector('text=Recent ingetrokken conclusies');
  await p.locator('text=Recent ingetrokken conclusies').first().scrollIntoViewIfNeeded(); await wait(300);
  await cap('De app trekt het signaal zelf in', 'En zegt eerlijk waarom: het lag aan ontbrekende gegevens, niet aan de dieren.', 6000);
  await top();
  await cap('Wat dit is', 'Een proefversie met verzonnen gegevens. Voor de volgende stap is een echte melkexport van uw bedrijf nodig, maar alleen met uw toestemming.', 7000);
  await cap('', '', 400);
  console.log('consolefouten:', errors.length ? errors : 'geen');
  const v = p.video(); await ctx.close(); console.log('video:', await v.path()); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
