"""ML provider: a multi-label random forest trained ONLY on simulated data (Wokwi ECU model + backend simulator).

Honesty contract: mode is "MODEL" but the model has never seen a real vehicle; every result says so, scores are NOT calibrated
probabilities (confidence stays None), and the transparent DEMO rules + DTC handling still run alongside it."""
import json
import logging
import math
from pathlib import Path

from app.ai import dtc as dtc_dict
from app.ai.features import featurize
from app.ai.mock_provider import MockRuleProvider, _max_sev, _SEV_FR
from app.schemas.ai import COMPONENTS, AIRequest, AIResult, ComponentState, Evidence, Fault
from app.schemas.common import L

log = logging.getLogger("autodiag.ml")
MODEL_DIR = Path(__file__).parent / "models"
MIN_SAMPLES = 20                       # training windows were 30-120 samples

# code -> rule fault id already produced by the DEMO rules (merged instead of listed twice)
_RULE_OF = {"P0217": "coolant_overtemp", "P0171": "lean_mixture", "P0300": "rough_idle"}
_CAUSES = {
    "P0115": ([L("Coolant temperature sensor or its wiring/connector", "Capteur de température du liquide ou son câblage/connecteur"),
               L("Reading inconsistent with the rest of the cooling data", "Mesure incohérente avec le reste des données de refroidissement")],
              [L("Compare with an independent temperature reading.", "Comparer avec une mesure de température indépendante."),
               L("Inspect the sensor connector and wiring.", "Inspecter le connecteur et le câblage du capteur.")]),
    "P0101": ([L("Dirty or faulty MAF sensor", "Débitmètre d'air encrassé ou défectueux"), L("Air leak after the MAF", "Fuite d'air après le débitmètre")],
              [L("Inspect and clean the MAF sensor.", "Contrôler et nettoyer le débitmètre."), L("Check intake ducting for leaks.", "Rechercher des fuites sur la ligne d'admission.")]),
    "P0120": ([L("Throttle/pedal position sensor or wiring", "Capteur de position papillon/pédale ou câblage"), L("Throttle body deposits", "Encrassement du boîtier papillon")],
              [L("Check throttle position against pedal input.", "Comparer la position du papillon à la pédale."), L("Inspect sensor wiring and clean the throttle body.", "Inspecter le câblage et nettoyer le papillon.")]),
    "P0217": ([L("Cooling system fault (coolant level, thermostat, fan)", "Défaut du refroidissement (niveau, thermostat, ventilateur)")],
              [L("Stop safely and let the engine cool.", "Arrêter le véhicule en sécurité et laisser refroidir.")]),
    "P0171": ([L("Air leak, low fuel pressure or MAF fault", "Prise d'air, pression carburant basse ou défaut MAF")], [L("Smoke-test the intake for leaks.", "Rechercher les prises d'air (test à la fumée).")]),
    "P0300": ([L("Ignition or injector fault, vacuum leak", "Défaut d'allumage ou d'injecteur, prise d'air")], [L("Read misfire counters per cylinder.", "Lire les compteurs de ratés par cylindre.")]),
}


class MLProvider:
    name = "sim-fault-rf-v1"

    def __init__(self) -> None:
        import joblib  # optional dependency: only needed when AI_PROVIDER=ml
        self.meta = json.loads((MODEL_DIR / "sim_fault_rf.json").read_text())
        self.model = joblib.load(MODEL_DIR / "sim_fault_rf.joblib")
        self.labels: list[str] = self.meta["labels"]
        self.thresholds: dict[str, float] = self.meta["thresholds"]
        if list(self.meta["features"]) != __import__("app.ai.features", fromlist=["x"]).feature_names():
            raise RuntimeError("model feature list does not match app.ai.features (train/serve skew): retrain with ml/train_sim_model.py")
        self.rules = MockRuleProvider()

    def recorded_parameters(self, fuel_type: str) -> list[str]:
        return self.rules.recorded_parameters(fuel_type)

    def analyzed_parameters(self, fuel_type: str) -> list[str]:
        return self.rules.analyzed_parameters(fuel_type)

    def scores(self, request: AIRequest) -> dict[str, float] | None:
        agg = {k: (v.mean, v.min, v.max, v.std) for k, v in request.aggregates.items()}
        if not agg or min(v.count for v in request.aggregates.values()) < MIN_SAMPLES:
            return None
        x = [featurize(agg)]
        if any(math.isnan(v) for v in x[0]):
            return None
        probs = self.model.predict_proba(x)
        return {c: float(p[0][1]) if p[0].shape[0] == 2 else 0.0 for c, p in zip(self.labels, probs)}

    def analyze(self, request: AIRequest) -> AIResult:
        base = self.rules.analyze(request)
        faults = {f.id: f for f in base.faults}
        limitations = [lim for lim in base.limitations if not lim.en.startswith(("No trained AI model", "No confidence score"))]
        limitations.insert(0, L("The ML model was trained ONLY on simulated data (Wokwi virtual ECU + backend simulator) and has never been validated on a real vehicle. "
                                "Its scores are not calibrated probabilities.",
                                "Le modèle ML a été entraîné UNIQUEMENT sur des données simulées (ECU virtuel Wokwi + simulateur du backend) et n'a jamais été validé sur un véhicule réel. "
                                "Ses scores ne sont pas des probabilités calibrées."))
        sc = self.scores(request)
        if sc is None:
            limitations.append(L(f"Window too short or incomplete for the ML model (needs ≥ {MIN_SAMPLES} samples): only the rule set was applied.",
                                 f"Fenêtre trop courte ou incomplète pour le modèle ML (≥ {MIN_SAMPLES} échantillons requis) : seules les règles ont été appliquées."))
        else:
            for code, p in sc.items():
                if p < self.thresholds[code]:
                    continue
                ev = Evidence(parameter="ml_score", observed=round(p, 2), unit="",
                              threshold=L(f"model score ≥ {self.thresholds[code]:.2f} (tuned on simulated validation runs)", f"score du modèle ≥ {self.thresholds[code]:.2f} (réglé sur des runs de validation simulés)"),
                              note=L(f"Simulation-trained model score for {code}: {p:.2f}.", f"Score du modèle entraîné en simulation pour {code} : {p:.2f}."))
                target = faults.get(_RULE_OF.get(code, ""), None) or faults.get(f"dtc_{code}")
                if target is not None:
                    target.evidence.append(ev)
                    if code not in target.related_dtc:
                        target.related_dtc.append(code)
                    continue
                info = dtc_dict.lookup(code)
                desc = info["description"] if info else None
                causes, recs = _CAUSES.get(code, ([], []))
                faults[f"ml_{code}"] = Fault(
                    id=f"ml_{code}", basis="model", severity=info["severity"] if info else "warning", component_ids=info["components"] if info else [],
                    related_dtc=[code], evidence=[ev], possible_causes=causes, recommendations=recs,
                    title=L(f"Possible {code}: {desc.en}" if desc else f"Possible {code}", f"{code} possible : {desc.fr}" if desc else f"{code} possible"))
        flagged = [f for f in faults.values() if f.severity in ("warning", "critical")]
        overall = "none"
        for f in faults.values():
            overall = _max_sev(overall, f.severity)
        comps = []
        for cid, label in COMPONENTS.items():
            linked = [f for f in flagged if cid in f.component_ids]
            old = next(c for c in base.components if c.id == cid)
            if linked:
                comps.append(ComponentState(id=cid, label=label, status="critical" if any(f.severity == "critical" for f in linked) else "warning", fault_ids=[f.id for f in linked]))
            else:
                comps.append(old)
        summary = (L(f"{len(flagged)} potential issue(s) flagged by the simulation-trained ML model and DEMO rules (highest severity: {overall}). Indications only, not confirmed faults.",
                     f"{len(flagged)} problème(s) potentiel(s) signalé(s) par le modèle ML (entraîné en simulation) et les règles DÉMO (gravité maximale : {_SEV_FR[overall]}). Indications, non des défauts confirmés.")
                   if flagged else
                   L("No anomaly flagged by the simulation-trained ML model or the DEMO rules. This does not confirm the vehicle is fault-free.",
                     "Aucune anomalie signalée par le modèle ML (entraîné en simulation) ni par les règles DÉMO. Cela ne confirme pas l'absence de défaut."))
        return AIResult(provider=self.name, mode="MODEL", is_trained_model=True, confidence=None, overall_severity=overall,  # type: ignore[arg-type]
                        summary=summary, faults=list(faults.values()), components=comps,
                        analyzed_parameters=base.analyzed_parameters, limitations=limitations)
