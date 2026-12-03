# Import, back-up, herstel en beheer

## Importeren

- **In de app**: *Gegevensbronnen* → bestand kiezen → (optioneel) profiel → *Importeren*. Alleen de eigenaar mag dit.
- **Via de opdrachtregel**: `cd backend && ../.venv/bin/python -m boerderijbrein.cli import <bestand> [--profiel <id>]`
- Hetzelfde bestand nog eens importeren verandert niets. Een bestand dat deels overlapt telt per record als "dubbel".
- Lees altijd het importverslag. Regels in quarantaine zijn **niet** aan een dier gekoppeld.
- Na import herberekent de worker de vensters, maakt een nieuwe graafsnapshot en draait de analyse. De status staat op *Gegevensbronnen* → *Verwerking en kennisgraaf*.

## Back-up

```bash
DATABASE_URL=postgresql://boer@localhost:55432/boerderijbrein scripts/backup.sh [doelmap]
```

Dit maakt `db.dump` (pg_dump, custom formaat), `raw.tgz` (ruwe aanleveringen), `tellingen.txt` en `SHA256SUMS`.
Bewaar back-ups buiten de machine en versleuteld; dat regelt dit script niet.

## Herstel (en hersteltest)

```bash
scripts/restore.sh backups/<stempel> postgresql://boer@localhost:55432/<doeldatabase>
```

Het script controleert de checksums, zet de database terug, pakt de ruwe bestanden uit en vergelijkt
de tellingen. Bij verschil stopt het met een foutcode. **Het overschrijft de doeldatabase.** Test een
herstel daarom eerst op een aparte database. Leg het resultaat vast in het beheerlogboek.

De kennisgraaf hoeft niet apart te worden teruggezet: hij staat als snapshot in de database en is
altijd opnieuw op te bouwen met `python -m boerderijbrein.cli graaf-herbouw`.

## Updates

1. Back-up maken.
2. Code bijwerken; `pip install -r backend/requirements.txt`; `npm ci && npm run build`.
3. `python -m boerderijbrein.cli migrate` (migraties in volgorde, elk in één transactie).
4. Herstarten. Openstaande opdrachten blijven bewaard en worden daarna verwerkt.

## Bewaking

- *Gegevensbronnen* toont per bron de laatste succesvolle import, de nieuwste gegevens en de achterstand ten opzichte van de verwachting.
- Een stilgevallen bron verschijnt op *Vandaag* onder **Gegevensproblemen**.
- Opdrachten die na 3 pogingen mislukken staan in tabel `job` met `last_error`: `SELECT id, kind, last_error FROM job WHERE last_error IS NOT NULL ORDER BY id DESC;`

## Verantwoordelijkheden (vast te leggen vóór ingebruikname)

| Taak | Eigenaar |
|---|---|
| Back-up en hersteltest | _nog toe te wijzen_ |
| Updates en migraties | _ontwikkelaar_ |
| Mappingprofielen bij gewijzigde exports | _ontwikkelaar, met boer_ |
| Gezondheidsprotocollen en drempels | _bedrijfsdierenarts_ |

Houd bronapparatuur en analyseomgeving gescheiden. De pilot krijgt alleen leesrechten op bronsystemen.
Publiceer de app niet zonder echte authenticatie en TLS op internet.
