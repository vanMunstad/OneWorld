"""Adaptercontract (§5.3) en ondersteuningsstatus.

Een adapter documenteert identiteit, gegevenstypen, eenheden, actualiteit, historie,
ophaalmethode, mapping, validatie, gezondheid en een EXPLICIETE ondersteuningsstatus.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

# Ondersteuningsniveaus, van zwak naar sterk. Een groene test is geen echte koppeling.
SUPPORT_LEVELS = ["ontworpen", "gesimuleerd", "getest_op_export", "verbonden", "operationeel_gevalideerd"]
SUPPORT_LABELS = {
    "ontworpen": "Ontworpen — alleen contract, geen toegang of data getest",
    "gesimuleerd": "Gesimuleerd — werkt op synthetische bestanden",
    "getest_op_export": "Getest op echte export",
    "verbonden": "Verbonden met een echte bron",
    "operationeel_gevalideerd": "Operationeel gevalideerd (betekenis, volledigheid, actualiteit, rechten)",
}


@dataclass
class DataTypeSpec:
    entity: str            # canonieke entiteit
    fields: list[str]
    units: dict[str, str]
    granularity: str
    expected_freshness: str
    verified: bool         # zijn veld/eenheid tegen echte documentatie of export gecontroleerd?


@dataclass
class AdapterContract:
    adapter_id: str
    name: str
    version: str
    vendor_family: str
    support_status: str
    access_routes: list[str]
    authentication: str
    data_types: list[DataTypeSpec] = field(default_factory=list)
    history_available: str = "onbekend"
    corrections_available: str = "onbekend"
    deletions_available: str = "onbekend"
    fetch_method: str = "onbekend"
    notes: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        d["support_label"] = SUPPORT_LABELS[self.support_status]
        return d


class NotConnected(RuntimeError):
    """Een ontworpen adapter heeft geen toegang; er wordt niets opgehaald of verzonnen."""
