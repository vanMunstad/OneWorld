# Nelis Boerderijbrein — prototype

Bedrijfsassistent voor melkveebedrijf Nelis (Baambrugge, circa 120 koeien). Hij koppelt
gegevens uit verschillende bronnen aan een **dagelijkse werklijst**, een **gedeeld koedossier**
en **onderzoek naar gezamenlijke groepssignalen**, met herleidbaar bewijs.

> **Alle dieren, aantallen, bronnen en gebeurtenissen in deze demo zijn SYNTHETISCH.**
> Er is nog geen enkele echte leverancierskoppeling. Leveranciersadapters (Lely, DeLaval, GEA,
> Nedap, CRV, UNIFORM-Agri, AgroVision) hebben de status *ontworpen*: alleen een contract, zonder
> toegang, endpoints of veldnamen.

## Wat werkt, wat is gesimuleerd, wat ontbreekt

| Onderdeel | Status |
|---|---|
| CSV/Excel-import met mappingprofielen, ruwe opslag + hash, idempotent, quarantaine, importverslag | **Werkt**, getest op synthetische bestanden |
| Identiteit: levensnummer + stalnummers met geldigheid, hergebruikt nummer, onzekere identiteit → quarantaine | **Werkt**, getest |
| Tijd: UTC + oorspronkelijke offset, bedrijfsdag Europe/Amsterdam, zomer-/wintertijd, "bekend sinds" | **Werkt**, getest |
| Berekeningen (vensters, groepsregel, individuele regel), deterministisch en met versie | **Werkt**; drempels zijn **demonstratie-instellingen** |
| Kleine RDF-ontologie, SHACL, graafprojectie als snapshot met checkpoint, SPARQL-sjablonen | **Werkt**, getest |
| Groepssignaal via de kennisgraaf (12/40 tegenover 2/68, 12 uitgesloten) | **Werkt**, getest |
| Tegenvoorbeeld onvolledige import: inspectie + automatische intrekking met historie | **Werkt**, getest |
| Zonnestroom en melkkoeling: import van uurwaarden, berekening met ijsbuffer, scherm *Energie* | **Werkt** op verzonnen uurwaarden, getest. **Alleen advies**: geen koppeling met omvormer, tank of koelmachine |
| Vandaag, Koeien (dossier), Taken, Gegevensbronnen, vaste vragen; mobiel, Nederlands | **Werkt**, met de browser doorlopen |
| Taalmodel | **Optioneel en standaard uit.** Alleen bewijscontrole en een nepprovider in tests; geen echte provider gekoppeld |
| Leveranciers-API's, JoinData | **Ontworpen**: niet gebouwd, toegang onbekend |
| Docker Compose | Geschreven, **niet uitgevoerd** (geen Docker-daemon in de ontwikkelomgeving) |
| Inloggen | **Alleen demo-tokens** (`X-Gebruiker`); niet geschikt voor productie |

Zie [`docs/validatieverslag.md`](docs/validatieverslag.md) voor wat is uitgevoerd en wat niet.

## Snel starten (zonder Docker)

Vereist: Python 3.12+ (getest met 3.13), Node 22, PostgreSQL 16-binaries (`initdb`, `pg_ctl`).

```bash
scripts/start.sh --demo      # lokale PostgreSQL in .data/pg, migraties, demo laden, server op :8000
```

Open http://localhost:8000. Rechtsboven kiest u de demogebruiker: Eigenaar, Medewerker,
Bedrijfsverzorger of Dierenarts (alleen lezen).

Handmatig, stap voor stap:

```bash
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
(cd frontend && npm ci && npm run build)
scripts/dev_pg.sh start
cd backend
../.venv/bin/python -m boerderijbrein.cli demo         # LET OP: maakt de database leeg
../.venv/bin/uvicorn boerderijbrein.api:app --port 8000
```

## Met Docker Compose (niet getest in deze omgeving)

```bash
cp .env.example .env    # zet een eigen POSTGRES_PASSWORD
docker compose up -d --build
docker compose exec app python -m boerderijbrein.cli demo
```

## Demoroute

`cli demo` laadt via de echte importcode: stallijst, groepen, rantsoenen, gebeurtenissen,
herkauwen (Excel), sensorgebeurtenissen, een late correctie en energie-uurwaarden. De melkingen importeert u zelf:

1. **Gegevensbronnen** → kies `data/demo/05_melkingen.csv` → *Importeren*. Lees het
   importverslag: 4 regels in quarantaine (onbekend nummer, hergebruikt stalnummer 381 in de
   tussenperiode, verlopen alias, ongeldige waarde) en 724 liter-metingen die níet naar kg
   worden omgerekend.
2. **Koeien** → zoek `381` → open het dossier: stalnummerhistorie, groepen in de tijd,
   lactatie, melk- en herkauwgrafiek (30-11 gearceerd: dag nog onvolledig).
3. **Vandaag** → *Groepssignaal voergroep Noord* → **Waarom zie ik dit?**: 12 van 40 tegenover
   2 van 68, 12 dieren niet vergelijkbaar, voorafgaande rantsoenwijziging (toen al geregistreerd),
   te controleren alternatieven.
4. **Bewijs**: afwijkende vensters, alle bewijsobjecten, bewijs rechtstreeks uit de kennisgraaf
   (snapshotversie + checkpoint), historie. *Controleer gegevens* vindt bij Noord geen
   gegevensprobleem.
5. **Maak taakvoorstel** → kies een verantwoordelijke en terugkommoment → **Bevestig taak**.
6. **Uitkomst vastleggen** → de taak is afgerond. Uitkomst en taak staan in het dossier en de graaf.

Tegenvoorbeeld: open *Groepssignaal voergroep Midden* → *Controleer gegevens*: op 26-11 mist bij
34 van 34 dieren een melking, allemaal van melkunit B. Importeer daarna
`data/demo/09_melkingen_aanvulling.csv`. Het signaal wordt ingetrokken (historie blijft) en er
verschijnt een gegevensprobleem. 50 regels in dat bestand waren al bekend en tellen als dubbel.

Zon en koeling: open **Energie**, kies een buffergrootte en bekijk een dag. Uitleg en aannames staan in
[`docs/energie.md`](docs/energie.md); het verhaal voor de demo in [`docs/demoscript.md`](docs/demoscript.md) en het
plan in [`docs/projectplan.md`](docs/projectplan.md).

Alles in één keer laden: `python -m boerderijbrein.cli demo --alles`.

## Testen

```bash
scripts/dev_pg.sh start
cd backend && ../.venv/bin/python -m pytest -q          # gebruikt database boerderijbrein_test
cd frontend && npm run typecheck
```

## Mappen

| Pad | Inhoud |
|---|---|
| `backend/boerderijbrein/importer/` | adaptercontract, register, mappingprofielen, importpipeline |
| `backend/boerderijbrein/analysis/` | dekking, vensters, regels, signalen en inspectie |
| `backend/boerderijbrein/graph/` | `ontology.ttl`, `shapes.ttl`, projectie, SPARQL-sjablonen |
| `backend/boerderijbrein/services/` | werklijst, dossier, taken, vaste vragen, demo, inrichting |
| `backend/boerderijbrein/migrations/` | databaseschema |
| `backend/boerderijbrein/seed/` | synthetische generator (vaste seed) en scenario |
| `backend/tests/` | betekenisvolle tests (§10.1) |
| `frontend/` | React/TypeScript mobiele webapp |
| `data/demo/` | gegenereerde synthetische voorbeeldbestanden |
| `evaluation/vragen.json` | evaluatieset (22 vragen, waaronder onthoudingsgevallen) |
| `docs/` | afbakening, architectuur, model en mappings, beheer, validatieverslag, voorstel voor een echte export |
