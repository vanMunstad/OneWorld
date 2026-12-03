"""Geteste SPARQL-querytemplates (competentievragen §6.4) met begrensde, getypeerde parameters.

Geen vrije SPARQL van gebruikers of een taalmodel: alleen deze templates, met initBindings.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import XSD

PREFIX = """PREFIX nb: <https://boerderijbrein.invalid/ont#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX prov: <http://www.w3.org/ns/prov#>
"""

TEMPLATES: dict[str, dict] = {
    # V1/V3/V4: vensters op analysedatum, met de voergroep die gold op het peilmoment
    "vensters_met_groep": {
        "vraag": "Welke dieren weken af, in welke voergroep zaten ze toen, en welke dieren vallen af wegens dekking?",
        "params": {"d": "date", "ref": "datetime", "metric": "string"},
        "sparql": PREFIX + """
SELECT ?animal ?animalRec ?label ?win ?winRec ?status ?reason ?dev ?ratio ?group ?groupCode ?mem ?memRec ?from ?to WHERE {
  ?win a nb:ObservationWindow ; nb:aboutAnimal ?animal ; nb:metric ?metric ; nb:analysisDate ?d ;
       nb:coverageStatus ?status ; nb:recordId ?winRec .
  OPTIONAL { ?win nb:deviating ?dev }
  OPTIONAL { ?win nb:ratio ?ratio }
  OPTIONAL { ?win nb:coverageReason ?reason }
  ?animal nb:recordId ?animalRec .
  OPTIONAL { ?animal rdfs:label ?label }
  OPTIONAL {
    ?mem a nb:Membership ; nb:member ?animal ; nb:inGroup ?group ; nb:validFrom ?from ; nb:recordId ?memRec .
    ?group nb:groupPurpose "voergroep" ; nb:code ?groupCode .
    OPTIONAL { ?mem nb:validTo ?to }
    FILTER (?from <= ?ref && (!BOUND(?to) || ?ref < ?to))
  }
}""",
    },
    # V2/V5: welk rantsoen werd aan de groep aangeboden en wat veranderde vóór het signaal; was het toen bekend?
    "rantsoenwijzigingen": {
        "vraag": "Welk rantsoen werd aan deze groep aangeboden, welke wijziging ging vooraf en was die toen geregistreerd?",
        "params": {"group": "iri", "start": "datetime", "ref": "datetime"},
        "sparql": PREFIX + """
SELECT ?offer ?offerRec ?code ?version ?desc ?from ?to ?recorded WHERE {
  ?offer a nb:RationOffer ; nb:offeredTo ?group ; nb:ofRation ?ration ; nb:validFrom ?from ;
         nb:recordedAt ?recorded ; nb:recordId ?offerRec .
  ?ration nb:code ?code ; nb:version ?version .
  OPTIONAL { ?ration rdfs:label ?desc }
  OPTIONAL { ?offer nb:validTo ?to }
  FILTER (?from <= ?ref && (!BOUND(?to) || ?to > ?start))
} ORDER BY ?from""",
    },
    # V5: groepswisselingen in de aanloop
    "groepswisselingen": {
        "vraag": "Welke dieren kwamen in de aanloopperiode in deze groep?",
        "params": {"group": "iri", "start": "datetime", "ref": "datetime"},
        "sparql": PREFIX + """
SELECT ?mem ?memRec ?animal ?from ?recorded WHERE {
  ?mem a nb:Membership ; nb:inGroup ?group ; nb:member ?animal ; nb:validFrom ?from ; nb:recordedAt ?recorded ; nb:recordId ?memRec .
  FILTER (?from >= ?start && ?from <= ?ref)
}""",
    },
    # V6: delen de afwijkende vensters dezelfde levering of hetzelfde apparaat?
    "gedeelde_herkomst": {
        "vraag": "Kunnen de afwijkingen samenhangen met dezelfde sensor, melkplaats of levering?",
        "params": {"d": "date", "metric": "string"},
        "sparql": PREFIX + """
SELECT ?win ?dev ?device ?deviceCode ?delivery ?deliveryLabel WHERE {
  ?win a nb:ObservationWindow ; nb:analysisDate ?d ; nb:metric ?metric ; nb:coverageStatus "voldoende" ; nb:deviating ?dev .
  OPTIONAL { ?win nb:usedDevice ?device . ?device nb:code ?deviceCode }
  OPTIONAL { ?win nb:derivedFromDelivery ?delivery . ?delivery rdfs:label ?deliveryLabel }
}""",
    },
    # V7: bewijs bij een signaal
    "bewijs_bij_signaal": {
        "vraag": "Welke bronrecords en berekeningen ondersteunen dit signaal?",
        "params": {"signal": "iri"},
        "sparql": PREFIX + """
SELECT ?ev ?type ?rec ?delivery WHERE {
  ?signal nb:hasEvidence ?ev . ?ev a ?type ; nb:recordId ?rec .
  OPTIONAL { ?ev nb:derivedFromDelivery ?delivery }
}""",
    },
    # V8: taak, uitvoerder en uitkomst
    "taken_en_uitkomsten": {
        "vraag": "Wie heeft een taak opgepakt en wat is daarna waargenomen?",
        "params": {"signal": "iri"},
        "sparql": PREFIX + """
SELECT ?task ?taskLabel ?status ?owner ?ownerLabel ?outcome ?text ?time ?by WHERE {
  ?task a nb:Task ; nb:forSignal ?signal ; nb:status ?status ; rdfs:label ?taskLabel .
  OPTIONAL { ?task nb:assignedTo ?owner . ?owner rdfs:label ?ownerLabel }
  OPTIONAL { ?outcome nb:ofTask ?task ; nb:text ?text ; nb:eventTime ?time ; prov:wasAttributedTo ?by }
}""",
    },
    # V9: geldige instructie op een moment
    "geldige_protocollen": {
        "vraag": "Welke instructies zijn op dit moment geldig, en wie keurde ze goed?",
        "params": {"at": "datetime"},
        "sparql": PREFIX + """
SELECT ?p ?code ?version ?kind ?title ?approvedBy ?from ?to WHERE {
  ?p a nb:Protocol ; nb:code ?code ; nb:version ?version ; nb:protocolKind ?kind ; rdfs:label ?title ; nb:validFrom ?from .
  OPTIONAL { ?p nb:approvedBy ?approvedBy }
  OPTIONAL { ?p nb:validTo ?to }
  FILTER (?from <= ?at && (!BOUND(?to) || ?at < ?to))
}""",
    },
    # Dossier: groep van een dier op een moment
    "groep_van_dier": {
        "vraag": "In welke voergroep zat dit dier op dit moment?",
        "params": {"animal": "iri", "at": "datetime"},
        "sparql": PREFIX + """
SELECT ?group ?code ?mem ?from ?to WHERE {
  ?mem a nb:Membership ; nb:member ?animal ; nb:inGroup ?group ; nb:validFrom ?from .
  ?group nb:code ?code .
  OPTIONAL { ?mem nb:validTo ?to }
  FILTER (?from <= ?at && (!BOUND(?to) || ?at < ?to))
}""",
    },
}


def _bind(kind: str, value):
    if kind == "date":
        if not isinstance(value, date):
            raise TypeError("datum verwacht")
        return Literal(value.isoformat(), datatype=XSD.date)
    if kind == "datetime":
        if not isinstance(value, datetime) or value.tzinfo is None:
            raise TypeError("tijdzonebewust tijdstip verwacht")
        return Literal(value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), datatype=XSD.dateTime)
    if kind == "string":
        if not isinstance(value, str) or len(value) > 100:
            raise TypeError("korte tekst verwacht")
        return Literal(value)
    if kind == "iri":
        if not isinstance(value, URIRef) or not str(value).startswith("https://boerderijbrein.invalid/id/"):
            raise TypeError("IRI binnen de eigen namespace verwacht")
        return value
    raise TypeError(kind)


def run(g: Graph, name: str, **params) -> list[dict]:
    t = TEMPLATES[name]
    if set(params) != set(t["params"]):
        raise TypeError(f"parameters voor {name}: {sorted(t['params'])}")
    bindings = {k: _bind(t["params"][k], v) for k, v in params.items()}
    res = g.query(t["sparql"], initBindings=bindings)
    out = []
    for row in res:
        out.append({str(var): (row[var].toPython() if row[var] is not None and hasattr(row[var], "toPython") else row[var])
                    for var in res.vars})
    return out
