"""Register van adapters. Alleen de generieke tabelimport werkt; leveranciersadapters zijn ontworpen."""
from __future__ import annotations

from .contract import AdapterContract, DataTypeSpec

TE_VERIFIEREN = "te verifiëren met leverancier/documentatie en een echte export"

GENERIC = AdapterContract(
    adapter_id="generic_tabular", name="Generieke CSV/Excel-import met mappingprofiel", version="1.0.0",
    vendor_family="generiek", support_status="gesimuleerd",
    access_routes=["bestandsupload door gebruiker (CSV ; of , gescheiden, UTF-8; Excel .xlsx eerste werkblad)"],
    authentication="geen (bestand wordt door ingelogde eigenaar aangeboden)",
    data_types=[
        DataTypeSpec("animal", ["levensnummer", "stalnummer + geldigheid", "naam", "geboortedatum"], {}, "per dier", "bij wijziging", False),
        DataTypeSpec("membership", ["dier", "groep", "vanaf", "tot", "geregistreerd_op"], {}, "interval", "bij wijziging", False),
        DataTypeSpec("observation", ["melking_id", "stalnummer", "tijdstip", "melk", "eenheid", "melkplaats"],
                     {"melk": "kg of L (niet omgerekend)"}, "per melking", "dagelijks (aanname demo)", False),
        DataTypeSpec("daily_observation", ["levensnummer", "datum", "herkauwen_min"], {"herkauwen_min": "min/dag"}, "per dag", "dagelijks (aanname demo)", False),
        DataTypeSpec("ration_offer", ["groep", "rantsoen", "versie", "aangeboden_vanaf/tot"], {}, "interval per groep", "bij wijziging", False),
        DataTypeSpec("farm_event", ["gebeurtenis_id", "soort", "datum", "geregistreerd_op"], {}, "per gebeurtenis", "bij registratie", False),
    ],
    history_available="ja, zolang de export historie bevat", corrections_available="ja: zelfde record-id met andere inhoud",
    deletions_available="nee (backlog: expliciete verwijderregels)",
    fetch_method="handmatige upload; idempotent op bestandshash en record-id; geen paginering nodig",
    notes="Getest op SYNTHETISCHE bestanden. Nog geen enkele echte leveranciersexport getoetst.",
)


def _vendor(adapter_id, name, family, routes, notes=""):
    return AdapterContract(
        adapter_id=adapter_id, name=name, version="0.0.0", vendor_family=family, support_status="ontworpen",
        access_routes=routes, authentication=TE_VERIFIEREN, data_types=[],
        fetch_method=TE_VERIFIEREN,
        notes="Geen API, endpoint, veldnamen of toegang aangenomen. " + notes,
    )


VENDORS = [
    _vendor("lely_horizon", "Lely Horizon", "Lely", ["officiële toegang (onbekend)", "JoinData indien gegevenstype beschikbaar", "export"],
            "Mogelijke gegevens: dieren, melkingen, gebeurtenissen, sensorgegevens — te verifiëren."),
    _vendor("delaval_delpro", "DeLaval DelPro / Plus", "DeLaval", ["leveranciersdocumentatie", "ondersteunde export"],
            "Geen API of datadekking veronderstellen."),
    _vendor("gea", "GEA en andere melksystemen", "GEA", ["gedocumenteerde interface of export"], "Per installatie vaststellen."),
    _vendor("nedap", "Nedap", "Nedap", ["gedocumenteerde integratie", "API of bestandsroute"],
            "Een beschikbare integratie hoeft niet alle velden te importeren of exporteren."),
    _vendor("crv", "CRV", "CRV", ["officiële route", "JoinData indien passend", "export"], "Geen universele dekking beloven."),
    _vendor("uniform_agri", "UNIFORM-Agri", "UNIFORM-Agri", ["officiële route", "export"], "Geen universele dekking beloven."),
    _vendor("agrovision", "AgroVision", "AgroVision", ["officiële route", "export"], "Geen universele dekking beloven."),
]

ADAPTERS = {a.adapter_id: a for a in [GENERIC, *VENDORS]}
