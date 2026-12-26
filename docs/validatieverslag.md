# Validatieverslag — eerste oplevering

Datum: 3 december 2026 · Omgeving: Linux-container (cloud), Python 3.13.18, Node 22.23.5,
PostgreSQL 16 (lokale cluster via `scripts/dev_pg.sh`), headless Chromium via Playwright.
**Alle resultaten gelden voor SYNTHETISCHE gegevens.** Niets hieronder bewijst iets over echte
leveranciersexports, gezondheidswinst of tijdwinst op het bedrijf.

## 1. Uitgevoerde controles en resultaten

| # | Controle | Commando / methode | Resultaat |
|---|---|---|---|
| V1 | Volledige testsuite (37 tests) | `cd backend && ../.venv/bin/python -m pytest -q` | **37 geslaagd**, 0 mislukt (± 3,5 min; iedere testmodule laadt de demo opnieuw via de echte importcode) |
| V2 | Frontend-typecontrole en build | `npm run typecheck`, `npm run build` | Geslaagd, geen fouten |
| V3 | Gebruikersroute in een echte browser (390×844, mobiel) | Playwright-script: import 05 via upload → Vandaag → dossier koe 381 → Noord-signaal → *Controleer gegevens* → bewijs → taakvoorstel → bevestigen → uitkomst → Midden-inspectie → import 09 → intrekking zichtbaar | Alle stappen geslaagd; **0 consolefouten**; schermafdrukken handmatig bekeken |
| V4 | Start vanaf schone kloon volgens de README | `git clone` → `PGPORT=55433 PORT=8001 scripts/start.sh --demo` → V3 tegen die server | Geslaagd (venv, `pip install`, `npm ci`, build, initdb, migraties, demo, server) |
| V5 | Persistentie na herstart | Server gestopt en opnieuw gestart; taak + uitkomst opgevraagd | Taak *afgerond* met uitkomsttekst aanwezig (ook als test: `test_full_route_task_confirm_outcome_persists`) |
| V6 | Back-up en herstel | `scripts/backup.sh` → `scripts/restore.sh` naar een aparte database | Checksums OK, **tellingen gelijk** (122 dieren, 31.625 waarnemingen, 1 taak, 1 uitkomst, 3 signalen), app op de herstelde database toont dezelfde signalen |
| V7 | Graaf herbouwen na herstel | `cli graaf-herbouw` op de herstelde database | Nieuwe snapshot heeft **dezelfde inhoudshash** als de laatste vóór de back-up; SHACL geldig |
| V8 | Determinisme van de generator | twee keer genereren, SHA-256 vergelijken | Alle 10 bestanden byte-identiek (na fix voor Excel-metadata) |
| V9 | Idempotente herimport (handmatig + test) | 09 twee keer via CLI | Tweede keer: "al eerder ingelezen, niets gewijzigd" |

### Kernuitkomsten van de demo (door de programmatuur berekend)

- Groepssignaal voergroep Noord, analysedatum 29-11-2026: **12 van 40** vergelijkbare dieren afwijkend
  tegenover **2 van 68** buiten de groep; **12** dieren niet vergelijkbaar (8 recent afgekalfd zonder
  basisperiode, 4 alleen liter-metingen). Voorafgaande rantsoenwijziging RANTSOEN-N v2 per 20-11, op tijd
  geregistreerd. Bewijs omvat graafsnapshotversie, 40 lidmaatschappen geldig op het peilmoment, 12 vensters,
  rantsoenaanbod en bronlevering.
- Individueel signaal koe 381 (melk én herkauwen, twee bronnen) op 28-11. Herkauwdata van 29-11 telt als
  onvolledig, omdat de sensorexport op 29-11 eindigt (dekkingsregel v1).
- Tegenvoorbeeld: Midden-signaal (34/34) → inspectie wijst naar melkunit B op 26-11 → na import van de
  aanvulling automatisch **ingetrokken** met revisiehistorie en twee gegevensproblemen.
- Import 05: 20.786 nieuw, 1 dubbel, 4 in quarantaine (stal 999, 381 in tussenperiode, verlopen alias 421,
  waarde "onbekend"); 724 liter-metingen niet omgerekend.

## 2. Dekking van de acceptatietests (§10.1)

| Test uit plan | Waar | Status |
|---|---|---|
| Zelfde import twee keer | `test_same_file_twice_creates_no_duplicates`, `test_overlapping_records_in_new_file_are_duplicates_not_new` | ✔ |
| Hetzelfde feit via twee bronnen | `test_conflicting_sources_visible_and_agreement_shows_both` | ✔ (conflict zichtbaar; geen bronvoorkeur ingesteld) |
| Hergebruikt stalnummer | `test_reused_stall_number_links_by_validity` | ✔ |
| Onzekere identiteit | `test_uncertain_identity_goes_to_quarantine_not_guessed`, `test_overlapping_stall_number_for_other_animal_refused` | ✔ |
| kg, liter, index, minuten | `test_units_not_converted_or_mixed`, `test_unknown_unit_quarantined` | ✔ (index niet in de demo) |
| Onvolledige dag of ontbrekende export | `test_incomplete_day_never_analysed`, `test_counterexample.py` | ✔ |
| Veranderde groepsindeling | `test_group_signal_uses_graph_with_valid_intervals_and_sources`, `test_graph_competency_group_at_time` | ✔ |
| Late correctie | `test_late_correction_respects_known_at`, `test_correction_keeps_history` | ✔ |
| Tegenstrijdige bronnen | zie twee bronnen | ✔ |
| Verlopen protocol | `test_expired_protocol_not_used_as_current` | ✔ |
| Ontbrekende gegevens | `test_excluded_animals_have_reasons_and_unknown_deviation`, `test_unanswerable_questions_abstain`, SHACL-regel | ✔ |
| Vertraagde kennisgraaf | `test_analysis_refuses_stale_snapshot` | ✔ |
| Graaf opnieuw opbouwen | `test_rebuild_is_reproducible` + V7 | ✔ |
| Taalmodel uitgeschakeld | hele suite draait met `LLM_PROVIDER=off`; `test_llm_off_and_citation_guard` | ✔ |
| Misleidende instructie in document | `test_misleading_document_is_data_not_instruction` | ✔ (beperkt: er is geen taalmodel dat de tekst leest) |
| Verkeerde bewijsverwijzing | `test_llm_off_and_citation_guard` (nepprovider) | ✔ |
| Onbevoegde gebruiker of ander bedrijf | `test_roles_and_farm_isolation` | ✔ |
| Netwerkonderbreking en herstart | `test_failure_rolls_back_and_retries_bounded`, `test_gives_up_after_max_attempts`, V5 | ✔ (gesimuleerde fout binnen een opdracht) |
| Back-up terugzetten | V6 (handmatig, met script) | ✔ handmatig; geen geautomatiseerde test |
| SHACL vindt bewust ongeldig voorbeeld | `test_shacl_finds_deliberately_invalid_example` | ✔ |
| Zomer-/wintertijd | `test_business_day_around_dst_end`, `test_ambiguous_*` | ✔ |

## 3. Niet uitgevoerd of geblokkeerd

| Controle | Reden |
|---|---|
| `docker compose up` | Geen Docker-daemon in deze omgeving. Dockerfile en compose zijn geschreven maar **niet getest**. |
| SAREF4AGRI- en AGROVOC-mapping | `saref.etsi.org` en de FAO-bronnen waren niet bereikbaar; termen zijn niet opgenomen. |
| PROV-O/SOSA tegen de officiële documenten | Namespaces komen uit kennis, zijn niet in deze sessie opgehaald. |
| ICAR ADE: inhoud van rantsoen-, afkalf- en attentieresources | Alleen bestandsnamen gezien; geen ICAR-JSON-uitwisseling gebouwd. |
| Echte leveranciersexport of API | Geen toegang en geen echte data (bewust). Status blijft *ontworpen*/*gesimuleerd*. |
| Functionele evaluatie §10.2 (drie varianten) | Evaluatieset gemaakt (`evaluation/vragen.json`, 22 vragen), maar **niet door mensen beoordeeld**; varianten 2 en 3 niet vergeleken (geen taalmodel). |
| Praktijkpilot, nulmeting, tijdwinst | Buiten de eerste oplevering. |
| Prestaties op echte schaal en oudere hardware | Niet gemeten. Demo: volledige demo laden ± 22 s; graaf ≈ 22.500 triples. |
| Toegankelijkheid (screenreader, contrast) en echte telefoons | Alleen een mobiele viewport in Chromium. |
| Offline/PWA-gedrag | Niet gebouwd (backlog). |
| Beveiligingsreview | Niet uitgevoerd; de authenticatie is alleen voor de demo. |

## 4. Bekende beperkingen en bevindingen

1. **Dekkingsregel v1 is grof**: een dag telt als volledig als de bron al een latere dag leverde. Daardoor
   ontstond het Midden-signaal (bewust als tegenvoorbeeld gehouden). De inspectie vindt het; regel v2 staat
   in de backlog.
2. Correcties op lidmaatschaps- en rantsoenintervallen: alleen het dichten van een open einde wordt
   automatisch verwerkt. Andere wijzigingen gaan naar quarantaine.
3. Quarantaine kan nog niet in de app worden opgelost.
4. Tijdens de ontwikkeling gevonden en opgelost: (a) de graafcache gebruikte alleen versienummers, waardoor na
   het herladen van de demo een oude graaf kon worden gebruikt; de sleutel bevat nu de inhoudshash.
   (b) De Excel-generator was niet byte-deterministisch. (c) Als root heeft `dev_pg.sh` een map nodig die
   gebruiker `postgres` kan bereiken; het script geeft daar nu een duidelijke fout over.
5. `DEMO_NOW` staat standaard op 30-11-2026 09:00. Zonder die demoklok zijn de synthetische bronnen
   "achterstallig".

## 5. Aanvulling 4 december 2026 — demofilmpje en verbeteringen

Bij het maken van het demofilmpje (`demo-video/`) is de route met de ogen van de boer doorlopen. Gevonden en verbeterd:

| Bevinding | Verbetering |
|---|---|
| Getallen met een punt als decimaalteken (`34.886` leest in het Nederlands als ruim 34 duizend) en verhoudingen als `0.73` | Nederlandse notatie (`34,9`) en procentueel verschil (`−27%`) in bewijstabel, signaal en dossier |
| Interne codes in beeld (`MGMT`, `SENS`, `melk_en_herkauwen`, `melk_massa_kg`) | Leesbare namen (Management, Sensoren, “melk én herkauwen”, Melk) |
| Een signaal met een afgeronde taak bleef op *Vandaag* staan alsof er niets mee gedaan was | Nieuw kopje **Al opgevolgd** met de uitkomst; het signaal telt niet meer mee als aandachtspunt (test toegevoegd) |
| “Voor 0 dieren in deze groep …” | Zin aangepast als er in de groep niemand ontbreekt |
| Datums als `2026-11-26` in gegevensproblemen en de gegevenscontrole | `26-11-2026` |
| Taak: “eigenaar Medewerker” (verwarrend naast de rol Eigenaar) | “verantwoordelijke” |
| Bewijs uit de kennisgraaf noemde een andere versie dan het signaal, zonder uitleg | Toont nu beide versies expliciet |

Na deze wijzigingen: testsuite **37 geslaagd** (`test_full_route_task_confirm_outcome_persists` uitgebreid), typecontrole
en build geslaagd, opname zonder consolefouten.

## 6. Aanvulling 9 december 2026 — nieuwe vormgeving

Vormgeving vernieuwd (lettertype Plus Jakarta Sans lokaal meegeleverd, geen externe lettertypedienst; automatische
donkere modus; navigatie met iconen; dagstart met begroeting en vier kerncijfers; koeienlijst met nummerlabels;
dossierkop met lactatiedagen en verandering melk/herkauwen). Bij het nakijken gevonden en opgelost:

| Bevinding | Verbetering |
|---|---|
| Het dossier toonde alleen vensters van de nieuwste analysedatum over alle meetgrootheden heen. Herkauwen loopt een dag achter, dus het herkauwvenster ontbrak | Nieuwste venster **per meetgrootheid**; test `test_dossier_shows_latest_window_per_metric` |
| Afkalfdatum als `2026-03-03` in de lactatietekst | `03-03-2026` |
| Pagina *Gegevensbronnen* breder dan het telefoonscherm (adaptertabel) | Koppelingen als inklapbare lijst; technische graafdetails ingeklapt |

Na deze wijzigingen: testsuite **38 geslaagd**, build geslaagd, schermen in licht en donker zonder consolefouten,
demofilmpje opnieuw opgenomen.

## 7. Aanvulling 26 december 2026 — zonnestroom en melkkoeling

| Controle | Resultaat |
|---|---|
| Volledige testsuite, in drie delen op aparte testdatabases | **45 geslaagd**, 0 mislukt (7 nieuw in `test_energy.py`) |
| Met de hand nagerekend voorbeeld, sluitende energiebalans per uur, melk altijd volledig gekoeld, laden nooit met netstroom | Geslaagd, als tests voor alle drie buffergroottes |
| Dag van 25 uur (wintertijd) en dag met ontbrekende uren | Geslaagd; een onvolledige dag krijgt geen uitkomst |
| Bestaande demobestanden 01 t/m 09 | Byte-identiek gebleven |
| Scherm *Energie* op telefoonformaat (390 en 320 px), licht en donker, mobiele demo | Geen consolefouten, geen horizontale overloop |

Niet gecontroleerd: het model tegen een echte ijsbuffer, echte zonopbrengst, echte tarieven. De kengetallen 14 en
20 kWh per 1.000 kg/liter komen uit zoekresultaten over documenten van RVO en de provincie Limburg (België); de documenten zelf
waren vanuit deze omgeving niet te openen. De wettelijke temperatuureisen zijn om dezelfde reden niet in de app opgenomen.
