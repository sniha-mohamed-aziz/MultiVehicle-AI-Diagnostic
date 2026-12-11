# Rapport — AutoDiag Pro (Dashboards & Simulateurs)

**Date :** 2026-12-08  
**Projet :** MultiVehicle-AI-Diagnostic (simulation uniquement, aucun véhicule réel)

## 1. Nom du dataset

### Dataset principal (simulé, utilisé par le projet)
- **Nom :** AutoDiag Pro — Wokwi Virtual ECU Synthetic Dataset (jeu de données synthétique simulé)
- **Emplacement :** `datasets/wokwi/` (manifest : `datasets/wokwi/manifest.json`)
- **Générateur :** `firmware/wokwi/tools/gen_dataset.py` (modèle ECU virtuel Wokwi, seed=1, période 500 ms)
- **Profils :** `petrol_1.6_i4` (et variantes diesel dans les fichiers dédiés)
- **Contenu :** échantillons JSONL de capteurs OBD-like + DTC + `ground_truth` (simulation)
- **Fichiers (exemples) :**
  - `normal_idle.jsonl`, `normal_drive_cycle.jsonl`, `hot_day_no_fault.jsonl`
  - `fault_p0300_idle.jsonl` (ratés), `fault_p0171_idle.jsonl` (mélange pauvre), `fault_p0115_cruise.jsonl` (capteur temp), `fault_p0101_cruise.jsonl` (MAF), `fault_p0217_cruise.jsonl` (surchauffe), `fault_p0120_cruise.jsonl` (papillon)
  - `multi_p0300_p0171.jsonl`, `multi_p0101_p0171_p0120.jsonl`
  - `diesel_normal.jsonl`, `diesel_p0217.jsonl`

### Dataset d'entraînement ML (optionnel, `AI_PROVIDER=ml`)
- **Nom :** AutoDiag Pro Simulated Training Dataset (runs modèle ECU Wokwi + simulateur backend)
- **Artefact généré :** `ml/work/sim_runs.pkl` (`python ml/gen_sim_dataset.py`)
- **Métriques :** `ml/reports/sim_model_eval.json` (macro-F1 ≈ 0.819 sur runs Wokwi non vus ; validation **simulateurs uniquement**, pas de véhicule réel)
- **Remarque :** config actuelle `AI_PROVIDER=mock` (fournisseur DEMO à règles).

### Dataset réel évalué (NON utilisé par le modèle livré)
- **Nom :** DieselOBD (K. Lounis, H. Mekki, W. Hadjab) — licence CC BY 4.0
- **Emplacement :** `datasets/external/dieselobd/` (`MASTER_TRAIN_11col_no_faultyobd.csv`, `MASTER_TEST_11col_no_faultyobd.csv`)
- **Statut :** évalué séparément, non intégré (ne généralise pas).

## 2. Captures des dashboards

### 2.1 Dashboard principal
![Dashboard principal](screenshots/dashboard.png)

*Vue : tableau de bord AutoDiag Pro (KPIs véhicules/sessions/fautes/alertes, activité récente, navigation).*

### 2.2 Simulateur 3D (Driving Simulator)
![Simulateur 3D](screenshots/simulator-3d.png)

*Vue : module 3D Driving Simulator (scène 3D voiture/route, commandes START/STOP/PAUSE/RESET, accélérateur/frein, injection de pannes P0300/P0171/P0217/P0115/P0101/P0120, scénarios, télémétrie & graphiques temps réel, journal d'événements, bouton RUN AI DIAGNOSIS, panneau de pilotage OBD/Wokwi).*

### 2.3 Page Diagnostic (Wokwi / OBD)
![Diagnostic](screenshots/diagnostic.png)

*Vue : page Diagnostic (source simulée ou Live device Wokwi/OBD emulator), analyse par le provider IA actif, DTC/résultats.*

## 3. Simulateurs disponibles

- **OBD ELM327 (logiciel)** : `scripts/elm327_emulator.py` + gateway `scripts/obd_gateway.py` (scénarios `normal`, `overheating`, `lean_mixture`, `rough_idle` ; modes `idle|cruise` ; option `--diesel`).
- **Wokwi Virtual ECU (ESP32 simulé)** : firmware `firmware/wokwi/` + gateway `scripts/ecu_gateway.py` (modes `idle/accel/cruise/decel`, injection fautes DTC).
- **Pilotage depuis le dashboard 3D (nouveau)** : flux simulé in-process contrôlé via `/api/simulator-control/*` (OBD/Wokwi) alimentant le buffer devices existant, visible dans Diagnostic → Live device. Les scripts externes restent supportés.

## 4. Limitations

- Projet **simulation uniquement** (pas de véhicule réel, pas d'adaptateur OBD réel).
- L'IA en mode par défaut est **DEMO (règles)** ; le modèle ML est entraîné/validé sur données simulées uniquement.
- Le modèle 3D est procédural simplifié (pédagogique).
- Captures prises en environnement local (frontend dev + backend apikey).
