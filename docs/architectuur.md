# Architectuurbeslissingen en gegevensstromen

## Gegevensstroom

```mermaid
flowchart TD
  F["Bestand (CSV/Excel)"] --> I["Importpipeline: hash, profiel, validatie, identiteit, eenheden, tijd"]
  I -->|"1 transactie"| P["PostgreSQL: ruwe levering, canonieke records, quarantaine, verslag + opdracht"]
  P --> W["Worker: herberekening vensters (venster-v1)"]
  W -->|"zelfde transactie + opdracht"| G["Graafprojectie → snapshot vN (checkpoint, SHACL)"]
  G --> A["Signaalanalyse: SPARQL-sjablonen op snapshot vN; tellingen in Python"]
  A -->|"signaal + revisie + bewijs"| P
  P --> UI["API → Vandaag / Koeien / Taken / Gegevensbronnen"]
  UI -->|"bevestigde taak, uitkomst, notitie"| P
```

## Beslissingen

| # | Beslissing | Reden | Alternatief / later |
|---|---|---|---|
| B1 | PostgreSQL is de enige bron van waarheid; de RDF-graaf is een herbouwbare projectie | Eén schrijfpad, geen dubbele schrijfacties vanuit de gebruiker | Aparte triplestore pas na prestatiemetingen |
| B2 | Wijziging en vervolgopdracht in één transactie (outbox-tabel `job`) | Geen verlies of dubbele verwerking bij uitval | — |
| B3 | Eén worker, opdrachten in volgorde, max. 3 pogingen, savepoint per opdracht | Eenvoudig en herstartbaar | Meerdere workers: `FOR UPDATE SKIP LOCKED` staat al klaar |
| B4 | Herberekeningen worden samengevoegd; een projectie zonder analyse wordt overgeslagen als er een latere wacht | Imports na elkaar kosten geen dubbel rekenwerk | — |
| B5 | Snapshot = volledige Turtle in `graph_snapshot` met versie, checkpoint, gegevensafkaptijd, inhoudshash en SHACL-uitslag | Atomair zichtbaar; nooit gemengde versies binnen één conclusie | Incrementele projectie bij grotere bedrijven |
| B6 | Analyse weigert een snapshot die ouder is dan de laatste vensterberekening (`GraphBehind`) | Acceptatie "vertraagde kennisgraaf" | — |
| B7 | Ruwe tijdreeksen alleen in PostgreSQL; de graaf bevat dieren, intervallen, vensters, signalen, taken en protocollen | Begrensde graaf (≈ 22.000 triples) | — |
| B8 | Tellingen, percentages, selectie en urgentie in Python; de tekst is een deterministisch sjabloon | Geen modelcijfers; het taalmodel is optioneel | — |
| B9 | Taalmodellaag: standaard uit; antwoorden alleen na bewijscontrole (bestaat, hoort bij het bedrijf, hoort bij dit signaal) | §9.2 | Echte provider = backlog |
| B10 | Frontend als statische build, geserveerd door FastAPI; hash-routing | Eén proces in de demo | Aparte webserver of PWA |
| B11 | Demoklok (`DEMO_NOW`) | Synthetische data eindigt op 30-11-2026 | `DEMO_NOW=off` voor de echte klok |
| B12 | Eigen namespace `https://boerderijbrein.invalid/` | Geen verzonnen standaard-URI's; `.invalid` is bewust geen echte domeinnaam | Definitieve namespace kiezen |

## Afwijkingen van de voorkeursbasis

Geen. Gebruikte versies: Python 3.13, FastAPI 0.165.1, psycopg 3.3.9, rdflib 7.6.0,
pySHACL 0.40.2, openpyxl 3.1.5, React 19.3.1, Vite 8.4.1 en TypeScript 5.9.3 (bewust 5.x, niet 7.x),
PostgreSQL 16. Alles is vastgelegd in `backend/requirements.txt` en `frontend/package-lock.json`.

## Regels en analyse (demonstratie-instellingen)

- **venster-v1**: basisperiode D−14 t/m D−8 (7 dagen), venster D−1 t/m D (2 dagen); analysedatums zijn de laatste 7 volledige dagen.
- **Dekking**: "voldoende" als alle basis- en vensterdagen waarnemingen hebben. Anders "onvoldoende" of "onvergelijkbaar" (alleen liters); in die gevallen is de afwijking onbekend (`NULL`).
- **groepsafwijking v1-demo**: ≥ 5 afwijkende dieren, ≥ 20% van de vergelijkbare groepsdieren en ≥ 2× het aandeel buiten de groep. Peilmoment voor groepslidmaatschap: 12:00 lokale tijd op de analysedatum. Per groep wordt de laatste datum waarop de regel geldt gebruikt.
- **melk_en_herkauwen v1-demo**: melkverhouding ≤ 0,85 én herkauwverhouding ≤ 0,80 op dezelfde datum; urgent (demo; af te stemmen met de dierenarts).
- Een signaal dat niet meer onderbouwd is, wordt ingetrokken: er komt een revisie bij en het bewijs wordt meegekopieerd. Er wordt niets verwijderd.

## Beveiliging en privacy in het prototype

- Synthetische data is de standaard; er worden geen gegevens naar externe diensten gestuurd.
- Geen geheimen in code; `.env.example` bevat alleen voorbeelden.
- Rollen worden op de server afgedwongen; iedere query filtert op het bedrijf van de gebruiker.
- Geïmporteerde tekst is data: er zijn geen vrije SQL- of SPARQL-paden, alleen sjablonen met getypeerde, begrensde parameters.
- Compose publiceert alleen op `127.0.0.1`.
- **Niet productierijp**: de demo-tokens, het ontbreken van TLS, de audit-log en rate limiting.
