# Demofilmpje voor Nelis

`boerderijbrein-demo-nelis.mp4` (± 3 min 20 s, staand formaat 720×1558, zonder geluid, met Nederlandse ondertitels).
Het filmpje volgt de route: melkexport inlezen → Vandaag → dossier koe 381 → groepssignaal voergroep Noord →
gegevenscontrole en bewijs → taak bevestigen → uitkomst vastleggen → tegenvoorbeeld voergroep Midden, dat na het
inlezen van de nagekomen melkingen automatisch wordt ingetrokken.

**Alle gegevens in het filmpje zijn verzonnen.** Er is geen enkele koppeling met een echt melksysteem.

## Opnieuw opnemen

```bash
scripts/start.sh --demo                      # verse demo op http://localhost:8000 (in een eigen terminal)
node scripts/demo-video.js demo-video        # schrijft een .webm naar demo-video/opname/
ffmpeg -i demo-video/opname/*.webm -c:v libx264 -pix_fmt yuv420p -crf 22 -preset slow \
       -movflags +faststart -vf scale=720:-2 demo-video/boerderijbrein-demo-nelis.mp4
```

De demo moet vers zijn: het script leest de melkexport zelf in en maakt een taak aan.
Opnemen in een headless browser toont het datumveld in Amerikaanse notatie (mm/dd/jjjj); op een Nederlandse telefoon
staat daar dd-mm-jjjj.

## Mobiele demo zonder server

`npm run build:mobiel` (in `frontend/`) bouwt de app met `VITE_OFFLINE=1`: in plaats van de server speelt de app
opgenomen antwoorden af. Opnemen: `cd backend && PYTHONPATH=. ../.venv/bin/python ../scripts/offline_snapshot.py
../frontend/dist-mobiel/offline-data.json` (gebruikt de testdatabase). Alleen de demoroute werkt: de twee demobestanden
inlezen, een taak voor het Noord-signaal maken, bevestigen en afronden (met eigen uitkomsttekst). Notities, intrekken,
afwijzen, historische weergave en downloaden geven een duidelijke melding.
