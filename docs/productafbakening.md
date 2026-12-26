# Productafbakening, aannames en backlog

## Productdoel (≤ 10 regels)

Nelis Boerderijbrein helpt de boer om van verspreide bedrijfsgegevens naar een uitvoerbare,
controleerbare actie te komen. De uitkomst van die actie blijft beschikbaar voor de volgende
beslissing. Drie toepassingen staan centraal: een onderbouwde dagstart, een gedeeld koedossier
met overdracht en onderzoek naar gezamenlijke afwijkingen binnen groepen. Ieder aandachtspunt is
herleidbaar tot bronrecords, regelversie, tijdvenster en gegevensdekking. Ontbrekend is
onbekend. Een verband is geen oorzaak. Het systeem stelt voor; de mens bevestigt. De meerwaarde
(doel: ≥ 30 minuten netto tijdwinst per dag) moet op het bedrijf worden aangetoond; dit prototype
claimt die winst niet.

## Eerste oplevering: wat is gebouwd

- Synthetische dataset: 120 aanwezige dieren (+1 afgevoerd), 90 dagen, vaste seed 20261203.
- Generieke CSV/Excel-import met 7 mappingprofielen, 4 gesimuleerde bronnen en lokale invoer.
- Canoniek model in PostgreSQL met geldigheid, "bekend sinds", correcties en historie.
- Afgeleide vensters, groepsregel (via de kennisgraaf) en individuele regel (twee bronnen).
- RDF-ontologie, SHACL-shapes, snapshot-projectie met checkpoint, 8 SPARQL-sjablonen.
- Taken (concept → bevestigd → uitkomst), notities met diercontrole, protocollen met geldigheid.
- Mobiele webapp in het Nederlands: Vandaag, Koeien, Taken en Gegevensbronnen, plus vaste vragen.
- Rollen eigenaar, medewerker en adviseur; isolatie tussen bedrijven.

## Aannames (te toetsen op het bedrijf)

| # | Aanname | Waarom nodig | Hoe toetsen |
|---|---|---|---|
| A1 | Een melksysteem kan melkingen per dier met tijdstip exporteren | Basis voor melkvensters | Voorbeeldexport bij verkenning |
| A2 | Het stalnummer in de export is een alias met geldigheid; het levensnummer is stabiel | Identiteit | Stallijst-export + gesprek over hernummeren |
| A3 | Twee melkingen per dag in de demo; echte frequentie kan variëren (robot) | Alleen demo | Echte export; de inspectie gebruikt de mediaan per dier |
| A4 | Een dag is "volledig" als de bron al gegevens van een latere dag leverde | Dekking v1 | Bekend zwak punt (zie tegenvoorbeeld); v2 per dier en melkplaats |
| A5 | Voergroepen zijn de relevante groepen voor rantsoen | Groepsanalyse | Gesprek met boer en voeradviseur |
| A6 | Herkauwminuten zijn als dagsamenvatting beschikbaar | Tweede bron | Voorbeeldexport sensorsysteem |
| A7 | Drempels (0,85 melk; 0,80 herkauwen; groepsregel) | Demo | Afstemmen met dierenarts; evaluatie in pilot |
| A8 | Eén bedrijf, één tijdzone (Europe/Amsterdam) | Bedrijfsdag | — |

## Open punten

- Nelis gebruikt de Lely-app. Welke machines, functies en koppelingen precies: na te gaan (zie [`lely-aanvulling.md`](lely-aanvulling.md)).
- Gegevensrechten en toegangsroute per bron (API, JoinData, export).
- Waar de pilot draait (lokale pc of Europese hosting), wie beheert en wie back-ups test.
- SAREF4AGRI- en AGROVOC-termen: niet geverifieerd en niet opgenomen (bronnen onbereikbaar vanuit de ontwikkelomgeving).
- Definitieve namespace voor de ontologie (nu de bewuste placeholder `https://boerderijbrein.invalid/`).

## Geprioriteerde backlog

1. **Echte export aansluiten** (zie `voorstel-echte-export.md`): nieuw profiel, betekenis- en volledigheidscontrole, status "getest op export".
2. **Dekkingsregel v2**: verwacht aantal melkingen per dier/melkplaats; signaal pas na dekkingscheck (zou het Midden-tegenvoorbeeld vooraf afvangen).
3. **Echte authenticatie**: wachtwoordloze login of OIDC, sessies, audit-log; demo-tokens verwijderen.
4. **Quarantaine afhandelen in de UI**: koppelen aan een bevestigd dier, of verwerpen met reden.
5. **Bronvoorkeur-regels** voor conflicten (vastgelegd per gegevenstype, met eigenaar).
6. **Offline gebruik (PWA)**: oude gegevens gemarkeerd tonen, notities als wachtende concepten.
7. **Vergelijking met eerdere situaties** (competentievraag 10).
8. **Taalmodelprovider** achter de bewijscontrole, alleen na keuze over route, kosten en AVG; evaluatie van varianten 2 en 3 (§10.2).
9. **Correctieroute voor intervallen** (lidmaatschap/rantsoen) met volledige historie in plaats van quarantaine.
10. **Expliciete verwijderingen** uit bronnen.
11. Spraaknotities: pas na een nuttig gebleken tekstworkflow.
12. Uitgesteld: rantsoenoptimalisatie, economie, energie, water, jongvee, weidegang.

Buiten scope, ook later zonder apart project: machines aansturen, diagnose, dosering, melkvrijgave, voeraanpassing.
