"""Regels en berekeningsinstellingen. ALLE DREMPELS ZIJN DEMONSTRATIE-INSTELLINGEN.

Praktijkregels krijgen een eigenaar, versie, bron, toepassingsbereik en evaluatiedatum;
gezondheidsgerelateerde interpretaties worden afgestemd met de bedrijfsdierenarts.
"""

WINDOW_CALC = {
    "calc_id": "venster-v1",
    "baseline_days": (14, 8),    # basisperiode: D-14 t/m D-8 (7 dagen, ruim vóór het venster)
    "window_days": (1, 0),       # venster: D-1 t/m D (2 dagen)
    "eval_days": 7,              # analysedatums: laatste 7 volledige dagen
}

METRICS = {
    "melk_massa_kg": {"label": "melk (kg/dag)", "source": "MELK", "threshold": 0.85, "aggregate": "som per dag"},
    "herkauwen_min_dag": {"label": "herkauwen (min/dag)", "source": "SENS", "threshold": 0.80, "aggregate": "dagwaarde"},
}

GROUP_RULE = {
    "rule_id": "groepsafwijking", "version": "1-demo",
    "owner": "ontwikkelteam (demo)", "status": "demonstratie-instelling, niet gevalideerd",
    "metric": "melk_massa_kg", "min_deviating": 5, "min_rate": 0.20, "min_rate_ratio": 2.0,
    "change_lookback_days": 14,
    "description": "Groep met ≥5 afwijkende dieren, ≥20% van de vergelijkbare groepsdieren en minstens "
                   "2× het aandeel buiten de groep (melk venster/basis ≤ 0,85).",
}

INDIVIDUAL_RULE = {
    "rule_id": "melk_en_herkauwen", "version": "1-demo",
    "owner": "ontwikkelteam (demo)", "status": "demonstratie-instelling, af te stemmen met dierenarts",
    "description": "Melk venster/basis ≤ 0,85 én herkauwen venster/basis ≤ 0,80 in dezelfde analysedatum "
                   "(twee onafhankelijke bronnen).",
    "urgency": "urgent",
}
