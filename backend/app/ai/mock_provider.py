"""DEMO provider: transparent rule-based heuristics. NOT a trained model.

* confidence is always None (no calibrated model confidence exists)
* thresholds are generic OBD-II rules of thumb, not manufacturer-specific
* every result is marked mode="DEMO"
"""
from app.ai import dtc as dtc_dict
from app.schemas.ai import (
    COMPONENTS,
    SENSOR_PARAMS,
    AIRequest,
    AIResult,
    ComponentState,
    Evidence,
    Fault,
)
from app.schemas.common import L, Localized

_SEV_RANK = {"none": 0, "info": 1, "warning": 2, "critical": 3}
_SEV_FR = {"none": "aucune", "info": "information", "warning": "avertissement", "critical": "critique"}

# DTCs that corroborate a rule-based fault (merged instead of listed twice)
_DTC_TO_RULE = {"P0217": "coolant_overtemp", "P0128": None, "P0171": "lean_mixture", "P0300": "rough_idle"}


def _max_sev(a: str, b: str) -> str:
    return a if _SEV_RANK[a] >= _SEV_RANK[b] else b


class MockRuleProvider:
    name = "mock-rules-v1"

    def recorded_parameters(self, fuel_type: str) -> list[str]:
        params = list(SENSOR_PARAMS)
        if fuel_type.lower() == "diesel":
            params = [p for p in params if not p.startswith("o2_")]
        return params

    def analyzed_parameters(self, fuel_type: str) -> list[str]:
        p = ["coolant_temp_c", "rpm", "speed_kmh"]
        if fuel_type.lower() != "diesel":
            p += ["o2_b1s1_v", "engine_load_pct"]
        return p

    # ------------------------------------------------------------------ rules
    def analyze(self, request: AIRequest) -> AIResult:
        agg = request.aggregates
        fuel = request.vehicle.fuel_type.lower()
        faults: dict[str, Fault] = {}
        evaluated: set[str] = set()
        limitations: list[Localized] = [
            L("No trained AI model is integrated. Results come from a rule-based DEMO provider.",
              "Aucun modèle d'IA entraîné n'est intégré. Les résultats proviennent d'un fournisseur DÉMO à base de règles."),
            L("Thresholds are generic OBD-II rules of thumb, not manufacturer-specific values.",
              "Les seuils sont des règles génériques OBD-II, pas des valeurs constructeur."),
            L("No confidence score is shown because no calibrated model exists.",
              "Aucun score de confiance n'est affiché car aucun modèle calibré n'existe."),
        ]
        if request.data_source == "simulated":
            limitations.append(L("Sensor values are SIMULATED, not measured on a physical vehicle.",
                                 "Les valeurs des capteurs sont SIMULÉES, non mesurées sur un véhicule réel."))
        if request.data_source == "wokwi":
            limitations.append(L("Sensor values come from the Wokwi virtual ECU (a software model on a simulated ESP32), not from a vehicle.",
                                 "Les valeurs des capteurs proviennent de l'ECU virtuel Wokwi (modèle logiciel sur un ESP32 simulé), pas d'un véhicule."))
        if request.data_source == "obd_emulator":
            limitations.append(L("Values come from a software ELM327/OBD-II emulator, not from a vehicle.",
                                 "Les valeurs proviennent d'un émulateur logiciel ELM327/OBD-II, pas d'un véhicule."))
        if fuel == "diesel":
            limitations.append(L("Oxygen-sensor analysis is skipped for diesel engines.",
                                 "L'analyse des sondes à oxygène est ignorée pour les moteurs diesel."))

        # R1 — coolant over-temperature
        t = agg.get("coolant_temp_c")
        if t:
            evaluated |= {"cooling", "engine"}
            if t.max >= 105:
                sev = "critical" if t.max >= 115 else "warning"
                faults["coolant_overtemp"] = Fault(
                    id="coolant_overtemp",
                    title=L("Possible engine overheating", "Surchauffe moteur possible"),
                    severity=sev, basis="rule", component_ids=["cooling", "engine"],
                    evidence=[Evidence(
                        parameter="coolant_temp_c", observed=round(t.max, 1), unit="°C",
                        threshold=L("≥ 105 °C warning, ≥ 115 °C critical (generic heuristic)", "≥ 105 °C avertissement, ≥ 115 °C critique (règle générique)"),
                        note=L(f"Peak coolant temperature {t.max:.1f} °C (mean {t.mean:.1f} °C).",
                               f"Température de liquide maximale {t.max:.1f} °C (moyenne {t.mean:.1f} °C)."))],
                    possible_causes=[
                        L("Low coolant level or leak", "Niveau de liquide bas ou fuite"),
                        L("Thermostat stuck closed", "Thermostat bloqué en position fermée"),
                        L("Cooling fan or water pump failure", "Défaut du ventilateur ou de la pompe à eau"),
                        L("Radiator blockage", "Radiateur obstrué"),
                        L("Faulty coolant temperature sensor (rule out by cross-check)", "Capteur de température défectueux (à écarter par recoupement)"),
                    ],
                    recommendations=[
                        L("Stop safely and let the engine cool before opening the cap.", "Arrêter le véhicule en sécurité et laisser refroidir avant d'ouvrir le bouchon."),
                        L("Check coolant level (cold) and look for leaks.", "Vérifier le niveau (à froid) et rechercher des fuites."),
                        L("Inspect thermostat and fan operation.", "Contrôler le thermostat et le fonctionnement du ventilateur."),
                        L("Confirm the reading with an independent temperature measurement.", "Confirmer la mesure avec un relevé de température indépendant."),
                    ])

        # R2 — persistently low O2 voltage (petrol / hybrid only)
        o2 = agg.get("o2_b1s1_v")
        if o2 and fuel != "diesel":
            evaluated |= {"fuel", "intake", "exhaust"}
            if o2.mean < 0.25 and (o2.max - o2.min) < 0.3:
                faults["lean_mixture"] = Fault(
                    id="lean_mixture",
                    title=L("Persistent low O2-sensor voltage (possible lean mixture)", "Tension de sonde O2 durablement basse (mélange pauvre possible)"),
                    severity="warning", basis="rule", component_ids=["fuel", "intake", "exhaust"],
                    evidence=[Evidence(
                        parameter="o2_b1s1_v", observed=round(o2.mean, 2), unit="V",
                        threshold=L("mean < 0.25 V with < 0.3 V swing (generic heuristic)", "moyenne < 0.25 V avec amplitude < 0.3 V (règle générique)"),
                        note=L(f"Mean {o2.mean:.2f} V, swing {o2.max - o2.min:.2f} V: no normal switching.",
                               f"Moyenne {o2.mean:.2f} V, amplitude {o2.max - o2.min:.2f} V : pas de commutation normale."))],
                    possible_causes=[
                        L("Intake air (vacuum) leak", "Prise d'air à l'admission"),
                        L("Low fuel pressure or clogged injector", "Pression de carburant basse ou injecteur encrassé"),
                        L("Contaminated MAF sensor", "Débitmètre d'air encrassé"),
                        L("Faulty or aged O2 sensor", "Sonde O2 défectueuse ou vieillie"),
                    ],
                    recommendations=[
                        L("Smoke-test the intake tract for leaks.", "Rechercher les prises d'air à l'admission (test à la fumée)."),
                        L("Measure fuel pressure with a gauge.", "Mesurer la pression de carburant au manomètre."),
                        L("Inspect and clean the MAF sensor.", "Contrôler et nettoyer le débitmètre d'air."),
                        L("Check O2 sensor response time.", "Vérifier le temps de réponse de la sonde O2."),
                    ])

        # R3 — irregular idle (only when the vehicle is idling)
        rpm, spd = agg.get("rpm"), agg.get("speed_kmh")
        if rpm and spd and spd.mean < 3 and rpm.mean < 1300:
            evaluated |= {"engine", "ecu"}
            if rpm.std >= 80:
                faults["rough_idle"] = Fault(
                    id="rough_idle",
                    title=L("Irregular idle speed (possible misfire or idle-control issue)", "Régime de ralenti irrégulier (raté d'allumage ou régulation du ralenti possible)"),
                    severity="warning", basis="rule", component_ids=["engine", "ecu"],
                    evidence=[Evidence(
                        parameter="rpm", observed=round(rpm.std, 0), unit="rpm",
                        threshold=L("idle RPM std-dev ≥ 80 rpm (generic heuristic)", "écart-type du ralenti ≥ 80 tr/min (règle générique)"),
                        note=L(f"Idle RPM std-dev {rpm.std:.0f} rpm around a mean of {rpm.mean:.0f} rpm.",
                               f"Écart-type du ralenti {rpm.std:.0f} tr/min autour d'une moyenne de {rpm.mean:.0f} tr/min."))],
                    possible_causes=[
                        L("Worn spark plugs or ignition coil", "Bougies usées ou bobine d'allumage défaillante"),
                        L("Injector fault", "Défaut d'injecteur"),
                        L("Vacuum leak", "Prise d'air"),
                        L("Throttle / idle-control deposits", "Encrassement du papillon / régulation du ralenti"),
                    ],
                    recommendations=[
                        L("Read misfire counters per cylinder.", "Lire les compteurs de ratés par cylindre."),
                        L("Inspect spark plugs and coils.", "Inspecter bougies et bobines."),
                        L("Check for vacuum leaks.", "Rechercher des prises d'air."),
                    ])

        # DTCs — merge with corroborated rule faults or list on their own
        known_dtc_seen: list[str] = []
        for code in request.dtc_codes:
            info = dtc_dict.lookup(code)
            if info is None:
                faults[f"dtc_{code}"] = Fault(
                    id=f"dtc_{code}", severity="info", basis="dtc", component_ids=[], related_dtc=[code],
                    title=L(f"Unrecognized code {code}", f"Code non reconnu {code}"),
                    evidence=[Evidence(parameter="dtc", note=L("Code not present in the generic dictionary.", "Code absent du dictionnaire générique."))],
                    recommendations=[L("Look up this code in the manufacturer's service information.", "Consulter ce code dans la documentation constructeur.")])
                continue
            known_dtc_seen.append(code)
            evaluated |= set(info["components"])
            rule_id = _DTC_TO_RULE.get(code)
            if rule_id and rule_id in faults:
                f = faults[rule_id]
                f.related_dtc.append(code)
                f.severity = _max_sev(f.severity, info["severity"])
            else:
                desc: Localized = info["description"]
                faults[f"dtc_{code}"] = Fault(
                    id=f"dtc_{code}", severity=info["severity"], basis="dtc", component_ids=info["components"], related_dtc=[code],
                    title=L(f"{code}: {desc.en}", f"{code} : {desc.fr}"),
                    evidence=[Evidence(parameter="dtc", note=L("DTC supplied with the diagnostic input; no corroborating sensor rule fired.",
                                                               "DTC fourni avec les données ; aucune règle capteur ne le corrobore."))],
                    recommendations=[L("Read freeze-frame data and follow the manufacturer's diagnostic procedure for this code.",
                                       "Lire les données de figement et suivre la procédure constructeur pour ce code.")])

        # components
        states: list[ComponentState] = []
        for cid, label in COMPONENTS.items():
            linked = [f for f in faults.values() if cid in f.component_ids and f.severity in ("warning", "critical")]
            if linked:
                worst = "critical" if any(f.severity == "critical" for f in linked) else "warning"
                states.append(ComponentState(id=cid, label=label, status=worst, fault_ids=[f.id for f in linked]))  # type: ignore[arg-type]
            else:
                states.append(ComponentState(id=cid, label=label, status="ok" if cid in evaluated else "not_evaluated"))  # type: ignore[arg-type]

        overall = "none"
        for f in faults.values():
            overall = _max_sev(overall, f.severity)
        flagged = [f for f in faults.values() if f.severity in ("warning", "critical")]
        if flagged:
            summary = L(f"{len(flagged)} potential issue(s) flagged by the DEMO rule set (highest severity: {overall}). These are heuristic indications, not confirmed faults.",
                        f"{len(flagged)} problème(s) potentiel(s) signalé(s) par les règles DÉMO (gravité maximale : {_SEV_FR[overall]}). Ce sont des indications heuristiques, non des défauts confirmés.")
        else:
            summary = L("No anomaly flagged by the DEMO rule set on the analyzed parameters. This does not confirm the vehicle is fault-free.",
                        "Aucune anomalie signalée par les règles DÉMO sur les paramètres analysés. Cela ne confirme pas l'absence de défaut.")

        return AIResult(
            provider=self.name, mode="DEMO", is_trained_model=False, confidence=None,
            overall_severity=overall,  # type: ignore[arg-type]
            summary=summary, faults=list(faults.values()), components=states,
            analyzed_parameters=self.analyzed_parameters(request.vehicle.fuel_type),
            limitations=limitations,
        )
