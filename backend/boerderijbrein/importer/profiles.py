"""Mappingprofielen voor de generieke CSV/Excel-adapter (versiebeheer per profiel).

De kolomnamen horen bij de SYNTHETISCHE demonstratiebestanden. Ze zijn geen veldnamen van
een leverancierssysteem. Voor een echte export wordt een nieuw profiel gemaakt en getoetst.
"""
from __future__ import annotations

PROFILES: dict[str, dict] = {
    "mgmt_stallijst_v1": {
        "label": "Stallijst (dieren, levensnummer, stalnummer met geldigheid)",
        "source_code": "MGMT", "entity": "animal",
        "required": ["levensnummer", "diernr", "diernr_vanaf"],
        "optional": ["diernr_tot", "naam", "geboortedatum", "afvoerdatum"],
        "icar": "icarAnimalCoreResource.identifier{id,scheme} (scheme: nog vast te stellen)",
    },
    "mgmt_groepen_v1": {
        "label": "Voergroep-lidmaatschappen met geldigheid",
        "source_code": "MGMT", "entity": "membership", "group_purpose": "voergroep",
        "required": ["lidmaatschap_id", "levensnummer", "groep", "vanaf"],
        "optional": ["tot", "geregistreerd_op"], "record_id": "lidmaatschap_id",
        "icar": "icarAnimalSetJoinEventResource / icarAnimalSetLeaveEventResource (te toetsen)",
    },
    "mgmt_gebeurtenissen_v1": {
        "label": "Gebeurtenissen managementpakket (afkalven)",
        "source_code": "MGMT", "entity": "farm_event",
        "required": ["gebeurtenis_id", "levensnummer", "soort", "datum"],
        "optional": ["geregistreerd_op"], "record_id": "gebeurtenis_id",
        "icar": "icarReproParturitionEventResource (te toetsen)",
    },
    "voer_rantsoenen_v1": {
        "label": "Aangeboden rantsoenversies per groep",
        "source_code": "VOER", "entity": "ration_offer",
        "required": ["registratie_id", "groep", "rantsoen", "versie", "aangeboden_vanaf"],
        "optional": ["omschrijving", "aangeboden_tot", "geregistreerd_op"], "record_id": "registratie_id",
        "icar": "icarRationResource / icarGroupFeedingEventResource (te toetsen)",
    },
    "melk_melkingen_v1": {
        "label": "Melkingen per dier (melksysteem-export)",
        "source_code": "MELK", "entity": "observation",
        "required": ["melking_id", "diernr", "tijdstip", "melk", "eenheid"],
        "optional": ["melkplaats", "levensnummer"], "record_id": "melking_id",
        # Alleen vastgelegde eenheden; geen omrekening liter <-> kg (dichtheid niet vastgelegd).
        "units": {"kg": ("melk_massa_kg", "kg"), "l": ("melk_volume_l", "L")},
        "assume_tz": "Europe/Amsterdam",
        "icar": "icarMilkingVisitEventResource.milkingStartingDateTime / milkingMilkWeight{unitCode=KGM,value}",
    },
    "sens_herkauwen_v1": {
        "label": "Herkauwminuten per dier per dag (sensorsysteem, Excel)",
        "source_code": "SENS", "entity": "daily_observation",
        "required": ["levensnummer", "datum", "herkauwen_min"],
        "optional": [], "record_id": None,  # fallback: levensnummer|datum (gedocumenteerd)
        "metric": ("herkauwen_min_dag", "min/dag"),
        "icar": "Geen rumination-resource gevonden in ICAR ADE v1.5.1-lijst; eigen begrip",
    },
    "sens_gebeurtenissen_v1": {
        "label": "Gebeurtenissen sensorsysteem (afkalven)",
        "source_code": "SENS", "entity": "farm_event",
        "required": ["gebeurtenis_id", "levensnummer", "soort", "datum"],
        "optional": ["geregistreerd_op"], "record_id": "gebeurtenis_id",
        "icar": "icarReproParturitionEventResource (te toetsen)",
    },
    "energie_uur_v1": {
        "label": "Energie per uur (zon, melkkoeling, overig verbruik, tanktemperatuur)",
        "source_code": "ENERGIE", "entity": "energy_hour",
        "required": ["meting_id", "uur_start", "zon_kwh", "koeling_kwh", "overig_kwh"],
        "optional": ["tanktemp_c"], "record_id": "meting_id", "assume_tz": "Europe/Amsterdam",
        "icar": "Geen: energie valt buiten het geverifieerde deel van ICAR ADE",
    },
}

# Profielen die dezelfde kolommen hebben worden op bestandsnaam onderscheiden.
NAME_HINTS = {"sensor": "sens_gebeurtenissen_v1"}


def detect_profile(header: list[str], filename: str) -> str | None:
    cols = {h.strip().lower() for h in header}
    matches = [pid for pid, p in PROFILES.items() if set(p["required"]) <= cols]
    if len(matches) > 1:
        for hint, pid in NAME_HINTS.items():
            if hint in filename.lower() and pid in matches:
                return pid
        matches = [m for m in matches if m not in NAME_HINTS.values()]
    return matches[0] if len(matches) == 1 else None
