# Zonnestroom en melkkoeling

**Vraag:** hoeveel melkkoeling kan op eigen zonnestroom, als de zon overdag schijnt en de melk 's ochtends vroeg en
aan het eind van de middag komt?

**Uitgangspunt:** melk wordt altijd direct gekoeld. Het koelen van melk wordt nooit uitgesteld tot de zon schijnt. Wat
wel kan schuiven is het maken van ijs in een buffer. Die koude wordt bij de volgende melkbeurt gebruikt.

**Grens:** het platform rekent en laat zien. Er is geen verbinding met een omvormer, tank of koelmachine en geen route
om iets te schakelen.

## Berekening `zonkoeling-v1-demo`

Per uur, in deze volgorde (`backend/boerderijbrein/analysis/energy.py`):

1. De buffer verliest 0,4% van zijn inhoud.
2. Is er koeling nodig, dan levert de buffer wat hij heeft. De bestaande koelmachine doet de rest in hetzelfde uur.
3. Zon gaat eerst naar het gewone verbruik en de directe koeling.
4. Wat overblijft laadt de buffer, met hooguit 10 kW en tot hij vol is. Er wordt nooit met netstroom geladen.
5. De rest wordt teruggeleverd; een tekort komt van het net.

Een dag met ontbrekende uren krijgt geen uitkomst. De buffer begint daarna weer leeg.

## Aannames

| Aanname | Waarde | Herkomst |
|---|---|---|
| Direct koelen, zonder voorkoeler | 14 kWh per 1.000 kg | RVO, via een zoekresultaat; document niet zelf ingezien |
| Koelen via een ijsbuffer | 20 kWh per 1.000 (bron: liter) | Energiebrochure provincie Limburg (België), idem |
| Melk per dag, zonnepanelen | 3.600 kg, 60 kWp | Verzonnen voor de demo |
| Laadvermogen, stilstandsverlies, buffergroottes | 10 kW, 0,4% per uur, 20/40/60 kWh | Verzonnen voor de demo |
| Tarieven in het scherm | € 0,25 en € 0,05 | Voorbeeld; de gebruiker vult eigen tarieven in |

Het verschil tussen kg en liter (circa 3%) is bij de 20 kWh niet omgerekend.

## Uitkomst op de verzonnen gegevens (89 volledige dagen, september t/m november)

| Buffer | Koeling op zon | Minder van het net | Minder teruggeleverd |
|---|---|---|---|
| geen | 5% | – | – |
| 20 kWh | 30% | 940 kWh | 1.470 kWh |
| 40 kWh | 48% | 1.742 kWh | 2.667 kWh |
| 60 kWh | 62% | 2.356 kWh | 3.623 kWh |

Er wordt meer zon ingezet dan er netstroom wordt bespaard: ijs maken kost extra stroom en een buffer verliest koude.
Deze getallen zeggen niets over het bedrijf van Nelis.

## Met een melkrobot

De demo gaat uit van twee melkbeurten per dag. Bij een robot komt de melk de hele dag binnen. Dezelfde verzonnen gegevens,
met de koeling gelijk verdeeld over het etmaal (losse berekening met dezelfde `simulate`; nog niet in het scherm):

| Buffer | Koeling op zon | Minder van het net |
|---|---|---|
| geen | 27% | – |
| 20 kWh | 67% | 838 kWh |
| 40 kWh | 81% | 1.476 kWh |
| 60 kWh | 87% | 1.660 kWh |

Een buffer voegt bij een robot dus minder toe, en boven 40 kWh nauwelijks nog iets.

## Eerst vergelijken: een voorkoeler

Een voorkoeler laat leidingwater of bronwater de eerste warmte uit de melk halen en verlaagt zo het stroomverbruik voor
koelen zelf. Een ijsbuffer verlaagt dat verbruik niet, maar verschuift het. Heeft Nelis al een voorkoeler, dan
is er minder te verschuiven en valt het voordeel van een buffer lager uit. Dit moet vóór een aanschaf worden nagerekend.

## Bestandsformaat (`energie_uur_v1`)

`meting_id; uur_start; zon_kwh; koeling_kwh; overig_kwh; tanktemp_c` (laatste kolom mag ontbreken). Kolomnamen zijn van ons,
niet van een leverancier. Zelfde bestand opnieuw inlezen verandert niets; een gecorrigeerde waarde bewaart de oude.
