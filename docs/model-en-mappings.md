# Canoniek model, mappingregister en adaptercontract

## Canonieke entiteiten (PostgreSQL, `migrations/0001_init.sql`)

| Entiteit (ontologie) | Tabel | Tijd en herkomst |
|---|---|---|
| Farm | `farm` | Ieder record draagt `farm_id` |
| Animal | `animal` | Stabiele `internal_key`, niet afgeleid van een stalnummer |
| Identifier/alias | `animal_identifier` | `scheme` (levensnummer, stalnummer), `valid_from`/`valid_to`, bron, levering |
| AnimalGroup | `animal_group` | `purpose`: voergroep, huisvestingsgroep of analysecohort |
| Membership | `membership` | Geldigheidsinterval + `recorded_at` + bronrecord |
| RationVersion / RationOffer | `ration_version`, `ration_offer` | Aanbod aan een groep met interval; geen individuele opname |
| Device | `device` | Melkplaats of sensor per bron |
| Observation | `observation` | Bronwaarde + broneenheid naast genormaliseerde waarde; UTC + offset; bedrijfsdag; `recorded_at`; correctie via `superseded_at/by` |
| FarmEvent | `farm_event` | `event_time`, `recorded_at` (bekend sinds), correcties met historie |
| ObservationWindow | `observation_window` | Afgeleid, `calc_id`, dekking, afwijking (`NULL` = onbekend) |
| Signal + revisies + Evidence | `signal`, `signal_revision`, `evidence` | Regelversie, snapshotversie, bewijs per revisie |
| Task / Outcome | `task`, `task_history`, `outcome`, `task_animal` | Statusovergangen met wie en wanneer |
| Note | `note` | Concept of bevestigd |
| Protocol / DocumentVersion | `protocol` | Soort (ervaring, werkinstructie, protocol_dierenarts), versie, eigenaar, goedkeuring, geldigheid, toepassingsgebied |
| Levering / import | `raw_delivery`, `import_run`, `quarantine_row` | SHA-256, opslagpad, verslag |

## Mappingregister

### Generieke tabelimport → canoniek (profielen in `importer/profiles.py`)

De kolomnamen horen bij de **synthetische** bestanden. Het zijn geen leveranciersvelden.

| Profiel | Bron | Kolom → canoniek | Eenheid | Recordsleutel |
|---|---|---|---|---|
| `mgmt_stallijst_v1` | MGMT | levensnummer → identifier(levensnummer); diernr + vanaf/tot → identifier(stalnummer, geldigheid); afvoerdatum → farm_event(afvoer) | — | levensnummer + periode |
| `mgmt_groepen_v1` | MGMT | lidmaatschap_id, levensnummer, groep, vanaf/tot, geregistreerd_op → membership | — | lidmaatschap_id |
| `mgmt_gebeurtenissen_v1` | MGMT | gebeurtenis_id, soort, datum, geregistreerd_op → farm_event | — | gebeurtenis_id |
| `voer_rantsoenen_v1` | VOER | groep, rantsoen, versie, aangeboden_vanaf/tot → ration_version + ration_offer | — | registratie_id |
| `melk_melkingen_v1` | MELK | diernr (alias op tijdstip), tijdstip, melk, eenheid, melkplaats → observation | `kg` → `melk_massa_kg`; `L` → `melk_volume_l` (**geen omrekening**) | melking_id |
| `sens_herkauwen_v1` | SENS | levensnummer, datum, herkauwen_min → observation `herkauwen_min_dag` | min/dag | fallback `levensnummer\|datum` (gedocumenteerd) |
| `sens_gebeurtenissen_v1` | SENS | als gebeurtenissen | — | gebeurtenis_id |

### ICAR ADE (geverifieerd: repository adewg/ICAR, standaardbranch ADE-1, release v1.5.1)

| Canoniek | ICAR ADE-resource / veld | Status |
|---|---|---|
| Observation `melk_massa_kg` | `icarMilkingVisitEventResource.milkingStartingDateTime` (UTC date-time); `milkingMilkWeight` = `icarMilkingMilkWeightType {unitCode (enum: "KGM"), value}` | Namen geverifieerd. Gevolg: **liters zijn géén geldig ICAR-melkgewicht**; `melk_volume_l` wordt niet als milkingMilkWeight uitgewisseld |
| device (melkplaats) | `milkingParlourUnit`, `milkingDeviceId`, `measureDeviceId` | Veldnamen gezien; betekenis per installatie toetsen |
| Animal identifier | `icarAnimalCoreResource.identifier` → `icarIdentifierType {id, scheme}` (beide verplicht; scheme in reverse-domain-formaat) | Geverifieerd; het juiste `scheme` voor NL-levensnummers is **nog niet vastgesteld** |
| Afkalven | `icarReproParturitionEventResource` | Bestandsnaam geverifieerd; velden niet geopend |
| Groepswisseling | `icarAnimalSetJoinEventResource` / `icarAnimalSetLeaveEventResource`, `icarGroupMovement*EventResource` | Bestanden gezien; keuze en velden te toetsen |
| Rantsoen | `icarRationResource`, `icarGroupFeedingEventResource`, `icarFeedIntakeEventResource` | Bestanden gezien; velden niet geopend |
| Herkauwen | geen resource met "rumination" in de naam gevonden | Eigen begrip `herkauwen_min_dag` |
| Attenties | `icarAttentionEventResource` | Later, voor bronattenties |

Er is nog geen ICAR-JSON-export of -import gebouwd; alleen het canonieke model is erop afgestemd.

### Ontologie → standaarden (`graph/ontology.ttl`)

| Eigen term | Standaardterm | Relatie | Verificatie |
|---|---|---|---|
| `nb:Delivery`, `nb:ObservationWindow`, `nb:FarmEvent`, `nb:Signal`, `nb:Outcome`, `nb:Protocol` | `prov:Entity` | `rdfs:subClassOf` | W3C PROV-O-namespace, uit kennis; niet in deze omgeving opgehaald |
| `nb:User` | `prov:Agent` | `rdfs:subClassOf` | idem |
| `nb:derivedFromDelivery`, `nb:hasEvidence` | `prov:wasDerivedFrom` | `rdfs:subPropertyOf` | idem |
| uitkomst → gebruiker | `prov:wasAttributedTo` | direct gebruikt | idem |
| `nb:Device` | `sosa:Sensor` | `rdfs:subClassOf` | W3C SOSA, uit kennis. Een melkplaats met meter meet melk; bij een melkplaats zonder eigen meter klopt dit niet → per apparaat toetsen |
| `nb:Animal`, `nb:AnimalGroup`, `nb:Farm` | SAREF4AGRI | **niet gemapt** | saref.etsi.org was niet bereikbaar; geen verzonnen URI's |
| labels | AGROVOC/SKOS | **niet toegevoegd** | niet geverifieerd |

Bewuste keuzes:
- `nb:ObservationWindow` is **geen** `sosa:Observation`: het is een berekende samenvatting, geen meethandeling.
- Een waarneming is geen diagnose. Toegang tot een waterpunt of een groepsrantsoen is geen individuele opname.

## Adaptercontract (§5.3) — per bron

Het contract staat in code (`importer/contract.py`, `importer/registry.py`) en is zichtbaar in de app
onder *Gegevensbronnen*.

| Adapter | Status | Wat bekend is |
|---|---|---|
| `generic_tabular` | **gesimuleerd** | CSV (`;` of `,`, UTF-8) en Excel .xlsx (eerste blad); idempotent op bestandshash en record-id; correcties via hetzelfde record-id met nieuwe inhoud; geen verwijderingen; quarantaine met reden; gezondheid via laatste import, nieuwste gegevens en achterstand |
| `lely_horizon` | ontworpen | API-documentatie voor derden bestaat (`api-integration.lely.com`, niet ingezien); aanmelding, kosten en rechten onbekend |
| `delaval_delpro` | ontworpen | Geen API of datadekking verondersteld |
| `gea` | ontworpen | Per installatie vaststellen |
| `nedap` | ontworpen | Integratie dekt mogelijk niet alle velden |
| `crv`, `uniform_agri`, `agrovision` | ontworpen | Geen universele dekking beloven |

Ondersteuningsniveaus: ontworpen → gesimuleerd → getest op export → verbonden → operationeel
gevalideerd. Een groene test is geen bewijs van een werkende leverancierskoppeling.
