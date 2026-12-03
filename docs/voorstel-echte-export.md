# Voorstel: eerste echte export aansluiten

Doel: van status *gesimuleerd* naar *getest op export* voor één bron, zonder het bronsysteem te wijzigen.

## Wat nodig is van het bedrijf

1. **Welk melksysteem en managementpakket** er draaien, met versie en abonnement. Welke functies leveren die al (dagelijkse prioriteiten, attenties)? Bouw alleen voor wat overblijft.
2. **Eén voorbeeldexport van melkingen** over minstens 21 aaneengesloten dagen, zoals de boer of leverancier die zelf maakt (CSV of Excel). Geen nieuwe software en geen API nodig.
3. **Een stallijst-export** met levensnummer en het nummer dat het melksysteem gebruikt.
4. **Toestemming**: schriftelijk akkoord van de boer om deze export lokaal te verwerken. Controleren of de leveranciersvoorwaarden dit toestaan.
5. Eventueel een **groepsindeling** met datums, of handmatige invoer daarvan.

## Verificatievragen bij de export

| Vraag | Waarom |
|---|---|
| Is het tijdstip begin of einde melking? Met of zonder tijdzone/offset? | Tijdregels, zomer-/wintertijd |
| Is de hoeveelheid in kg of liter? Gemeten of berekend? Is de meter geijkt? | Eenheden; geen ongefundeerde omrekening |
| Welk diernummer staat erin: responder, stalnummer of levensnummer? Wordt het hergebruikt? | Identiteit |
| Heeft iedere regel een unieke, stabiele sleutel? | Idempotente herimport; anders een gedocumenteerde fallback |
| Hoe zien correcties en verwijderingen eruit? | Historie |
| Hoe vaak wordt er geëxporteerd, en tot welk moment is de export volledig? | Dekkingsregel |
| Staan afgekeurde of gescheiden melkingen erin? | Betekenis |
| Hoeveel melkingen per dag zijn normaal per dier (robot/stal)? | Dekkingsregel v2 |

## Werkwijze

1. Bestand in een aparte, niet-gedeelde testomgeving zetten (zelfde code, eigen database).
2. Een nieuw profiel `<leverancier>_melkingen_v1` schrijven met de gecontroleerde kolombetekenis.
3. Importeren. Het importverslag en de quarantaine samen met de boer doorlopen.
4. Steekproef: 10 dieren × 3 dagen vergelijken met het scherm van het bronsysteem.
5. De status van de bron wordt pas *getest op export* als de steekproef klopt. *Verbonden* of *operationeel gevalideerd* vraagt meer (echte bron bereikt; betekenis, volledigheid, actualiteit en rechten gecontroleerd).

## Wat daarna toetsbaar wordt

| Functie | Toetsbaar met alleen melkexport + stallijst? |
|---|---|
| Koedossier met melkreeks en stalnummerhistorie | Ja |
| Import-idempotentie, quarantaine en dekking op echte data | Ja |
| Individuele melkafwijking t.o.v. eigen basis | Ja (drempel nog af te stemmen) |
| Groepssignaal | Alleen met betrouwbare groepsindeling (export of handmatig) |
| Combinatieregel melk + herkauwen | Nee: tweede bron nodig (sensorexport) |
| Rantsoenverband | Nee: rantsoenregistratie nodig (voerleverancier of invoer) |
| Tijdwinst | Pas in de pilot met nulmeting (§10.3) |

## Wat niet gebeurt zonder expliciete toestemming

- Echte bedrijfsgegevens naar een externe dienst sturen (inclusief een taalmodel).
- Een betaalde dienst of licentie afnemen.
- Iets terugschrijven naar een bronsysteem.
