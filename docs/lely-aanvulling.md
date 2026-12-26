# Wat het Boerderijbrein toevoegt naast Lely

Lely blijft de plek voor de koe en de machines. Het Boerderijbrein doet wat daartussen en daarbuiten valt: verbanden over meerdere bronnen, opvolging van werk, energie en papierwerk. Wat Lely al goed doet, bouwen we niet na.

## Wat we aan Lely overlaten

Volgens Lely doet Horizon dit al. Of Nelis het ook gebruikt, controleren we samen op het scherm.

- Koeien aanwijzen die aandacht nodig hebben, en tochtige koeien melden
- Koeien automatisch naar een plek op het bedrijf sturen, bijvoorbeeld voor bekappen of insemineren
- Behandelplannen bijhouden, en melk apart houden na een behandeling
- Taken en handelingen onderweg vastleggen in de app
- Vooruitkijken naar melkproductie en verwachte afkalvingen

Het prototype overlapt hier deels mee. De melding over koe 381 en het koedossier zijn voor Nelis waarschijnlijk niet nieuw. Het groepssignaal, de controle op ontbrekende gegevens, de uitkomst bij een taak en het energiedeel lijken dat wél.

## Met de Lely-gegevens

| Idee | Wat Nelis ervan merkt | Wat automatisch gaat | Nodig |
| --- | --- | --- | --- |
| Oorzaak zoeken bij een groep | "12 koeien minder melk sinds de nieuwe kuil open is", met bewijs | Lely-gegevens naast voer, weer en water leggen | Lely-koppeling, datum van nieuwe voerpartij |
| Heeft het geholpen? | Na een paar dagen zien of een ingreep effect had | Terugkijken naar melk en herkauwen na elke afgeronde taak | Lely-koppeling, uitkomst per taak |
| Eén ochtendbericht | Lely-attenties, energie en overig werk in één lijst van hooguit vijf punten | Elke ochtend klaarzetten, dubbele meldingen samenvoegen | Lely-koppeling |
| Bezoek dierenarts of voeradviseur | Vooraf een blad met de koeien en vragen van deze week | Concept maken; Nelis keurt goed voor verzending | Lely-koppeling, afsprakenlijst |
| Meldingen die niets opleveren | Zien welke attenties bijna nooit tot actie leiden | Tellen per soort attentie; Nelis past de instelling zelf aan in Lely | Attenties of handmatige registratie |

## Buiten Lely

| Idee | Wat Nelis ervan merkt | Wat automatisch gaat | Nodig |
| --- | --- | --- | --- |
| Zon slim gebruiken | Advies wanneer koeling, warm water en voer mengen het best kunnen draaien | Dagadvies op basis van zon en verbruik | Meters, omvormer, weersverwachting |
| Tankwacht | Bericht als melk te langzaam koelt of te warm blijft | Bewaken, dag en nacht | Tankgegevens of losse sensor; norm van de zuivelafnemer |
| Waterwacht | Bericht bij een lek of als een groep minder drinkt | Bewaken per stal | Watermeter met uurstand |
| Hittestress | Een dag vooraf weten dat het warm wordt | Weersverwachting omzetten in een takenlijst | Weerdienst, eventueel stalsensor |
| Voervoorraad | Weten wanneer kuil of krachtvoer op is | Einddatum berekenen; bestelling als concept | Voorraad en verbruik per dag |
| Papierwerk | Melkuitslagen, facturen en mestcijfers staan bij elkaar | Verzamelen en vergelijken; Nelis dient in | Exports en documenten |
| Overdracht | Een invaller weet meteen wat er speelt | Lijst van open werk in gewone taal | Taken in de app |
| Onderhoud | Op tijd zien welke machine aandacht nodig heeft | Herinneringen en storingen per machine bijhouden | Onderhoudslijst |

## Hoe ver de automatisering gaat

1. **Verzamelen en controleren:** altijd automatisch.
2. **Signaleren:** automatisch, met bewijs en met wat er ontbreekt.
3. **Klaarzetten:** taak, bericht of bestelling als concept. Nelis bevestigt.
4. **Schakelen van apparaten:** niet in dit project. Later hooguit voor bijvoorbeeld warm water, via de installateur en binnen vaste grenzen.

Nooit automatisch: diagnose, medicijnen, melk vrijgeven, voer aanpassen of robotinstellingen wijzigen.

## Waar we mee beginnen

1. **Lely-gegevens lezen, zonder iets terug te schrijven.** Zonder deze stap blijft al het andere een demo.
2. **Oorzaak zoeken en opvolgen.** Dit legt Lely naast voer, water en weer, en laat zien of een ingreep hielp.
3. **Zon, koeling en tankwacht.** Dit kan los van de Lely-koppeling starten, met alleen meters.

Daarna volgt het ochtendbericht, als er genoeg bronnen zijn om het nuttig te maken. De rest wacht op wat Nelis belangrijk vindt.

## Toegang tot de Lely-gegevens

Lely heeft [API-documentatie voor derden](https://api-integration.lely.com/index.html). Die noemt onder meer dieren, afkalvingen, inseminaties, melkbeurten, melkkwaliteit, voer, activiteit en herkauwen. Dat dekt de koegegevens die het Boerderijbrein nodig heeft.

De boer moet elke koppeling met een derde partij zelf goedkeuren en kan die weer uitzetten, volgens het [datahandvest van Lely](https://www.lely.com/gb/legal/data-charter/). Hoe een ontwikkelaar toegang krijgt en wat het kost, weten we nog niet. Dat vragen we aan het Lely Center.

Lukt dat niet snel, dan beginnen we met een rapport uit Horizon. Of dat als bestand kan worden bewaard, moeten we nog nagaan. [JoinData](https://www.lltb.nl/nieuwsberichten/website/2019/04/lely-en-joindata-slaan-handen-ineen) werkt sinds 2019 samen met Lely; of die route nu werkt, is niet bevestigd.

## Een melkrobot verandert het zonverhaal

Melkt Nelis met een robot, dan komt er dag en nacht melk binnen. Er valt dan vanzelf meer koeling samen met de zon, en een ijsbuffer voegt minder toe. De demo rekent nu met twee melkbeurten per dag.

| Verzonnen gegevens, 89 dagen | Koeling op zon zonder buffer | Met buffer van 40 kWh | Minder stroom van het net door de buffer |
| --- | --- | --- | --- |
| Twee melkbeurten per dag | 5% | 48% | 1.742 kWh |
| Robot, gelijkmatig over de dag | 27% | 81% | 1.476 kWh |

## Vragen voor een uur achter het scherm

- [ ] Is er een melkrobot, en welke andere Lely-machines staan er?
- [ ] Welke schermen in Horizon opent Nelis elke dag, en welke nooit?
- [ ] Welke meldingen worden weggeklikt?
- [ ] Wat wordt nog overgetypt, geappt of op papier bijgehouden?
- [ ] Welke andere programma's draaien er, en wat is al aan Lely gekoppeld?
- [ ] Kost de laatste tijd iets veel tijd dat niets met een koe te maken heeft?
- [ ] Mag het Lely Center meedenken over de koppeling?

## Bronnen

Gelezen als zoekresultaat op 26 december 2026; de pagina's zelf waren niet te openen. Functies kunnen inmiddels zijn gewijzigd.

- [Lely Horizon](https://www.lely.com/solutions/farm-management-software/horizon/)
- [Routing en filters in Horizon](https://www.lely.com/farming-insights/horizon-explained-routing-filtering/)
- [Behandelplannen in Horizon](https://www.lely.com/gb/farming-insights/horizon-explained-health-treatment/)
- [Vooruitblik in Horizon, Melkvee](https://www.melkvee.nl/artikel/770711-lely-horizon-bewijst-de-kracht-van-data)
