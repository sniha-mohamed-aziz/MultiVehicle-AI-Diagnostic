"""Small generic OBD-II DTC dictionary (SAE J2012 generic powertrain codes only).

Manufacturer-specific codes are intentionally absent: they are reported as "unrecognized".
"""
import re

from app.schemas.common import Localized

DTC_PATTERN = re.compile(r"^[PCBU][0-3][0-9A-F]{3}$")

# code -> (en, fr, component_ids, severity)
_DTC: dict[str, tuple[str, str, list[str], str]] = {
    "P0217": ("Engine coolant over-temperature condition", "Condition de surchauffe du liquide de refroidissement", ["cooling", "engine"], "critical"),
    "P0128": ("Coolant thermostat: temperature below regulating temperature", "Thermostat : température inférieure à la température de régulation", ["cooling"], "warning"),
    "P0171": ("System too lean (bank 1)", "Mélange trop pauvre (rangée 1)", ["fuel", "intake", "exhaust"], "warning"),
    "P0172": ("System too rich (bank 1)", "Mélange trop riche (rangée 1)", ["fuel", "intake", "exhaust"], "warning"),
    "P0300": ("Random/multiple cylinder misfire detected", "Ratés d'allumage aléatoires/multiples détectés", ["engine"], "warning"),
    "P0301": ("Cylinder 1 misfire detected", "Raté d'allumage détecté sur le cylindre 1", ["engine"], "warning"),
    "P0087": ("Fuel rail/system pressure too low", "Pression de rampe/circuit de carburant trop basse", ["fuel"], "warning"),
    "P0115": ("Engine coolant temperature sensor circuit malfunction", "Dysfonctionnement du circuit du capteur de température du liquide de refroidissement", ["cooling", "ecu"], "warning"),
    "P0120": ("Throttle/pedal position sensor A circuit malfunction", "Dysfonctionnement du circuit du capteur de position du papillon/pédale A", ["intake", "ecu"], "warning"),
    "P0101": ("Mass air flow circuit range/performance", "Débitmètre d'air massique : plage/performance du circuit", ["intake"], "warning"),
    "P0420": ("Catalyst system efficiency below threshold (bank 1)", "Rendement du catalyseur inférieur au seuil (rangée 1)", ["exhaust"], "warning"),
    "P0335": ("Crankshaft position sensor A circuit", "Circuit du capteur de position du vilebrequin A", ["engine", "ecu"], "warning"),
    "P0606": ("Control module processor fault", "Défaut du processeur du module de commande", ["ecu"], "critical"),
}


def is_valid_format(code: str) -> bool:
    return bool(DTC_PATTERN.match(code))


def lookup(code: str) -> dict | None:
    row = _DTC.get(code)
    if not row:
        return None
    en, fr, comps, sev = row
    return {"description": Localized(en=en, fr=fr), "components": comps, "severity": sev}


def known_codes() -> list[str]:
    return sorted(_DTC)
