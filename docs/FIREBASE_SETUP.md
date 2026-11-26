# Connecter AutoDiag Pro à votre projet Firebase

> **État** : le code est prêt, mais **rien n'est connecté** tant que vous n'avez pas créé votre projet Firebase et rempli
> `frontend/.env` et `backend/.env`. Aucune clé n'est fournie dans ce dépôt, et l'application l'indique clairement
> (écran « Firebase is not configured », `/api/health` → `"firebase": "not configured"`).

## Architecture en bref

| Couche | Rôle |
|---|---|
| **Firebase Authentication** (navigateur) | Inscription, connexion, mot de passe oublié, session persistante. Le navigateur n'obtient qu'un *ID token*. |
| **FastAPI + Firebase Admin SDK** | Vérifie chaque ID token (signature, expiration, révocation), applique rôles et propriété. Seul à écrire dans Firestore. |
| **Custom claims** `role` (`admin`/`technician`) et `status` (`active`/`pending`/`disabled`) | Posés **uniquement** par le backend. Un client ne peut pas se promouvoir. |
| **SQL (SQLite/PostgreSQL)** | Reste la base de référence (CIN chiffré, séries de capteurs). |
| **Firestore** | Miroir écrit par le backend : `users`, `customers` (nom + CIN **masqué**), `vehicles` (plaque **masquée**, sans carte grise ni VIN), `diagnostics` (agrégats, DTC, constats IA, pas les séries brutes), `reports`, `activity_logs`. Règles strictes : lecture propriétaire/admin, **aucune écriture client**. |

Parcours : inscription → compte `pending` → un admin approuve → le technicien accède à **ses** données uniquement ;
l'admin voit tout. Les rapports PDF/QR ne sont accessibles qu'au propriétaire ou à un admin ; la page publique
`/verify/<code>` ne montre jamais de données personnelles (ni CIN, ni nom, ni plaque).

## Étape 1 — Créer le projet Firebase (console)

1. <https://console.firebase.google.com> → **Ajouter un projet** (nom libre, Analytics non nécessaire).
2. **Build → Authentication → Commencer → Sign-in method** → activer **E-mail/Mot de passe** (laisser « lien par e-mail » désactivé).
3. *(Recommandé)* Authentication → **Paramètres → Protection contre l'énumération des e-mails** : activer.
4. Authentication → **Paramètres → Domaines autorisés** : `localhost` est déjà présent ; ajoutez votre domaine de production plus tard.
5. **Build → Firestore Database → Créer une base** → mode **Production** → région proche (ex. `eur3` / `europe-west`).
6. **Paramètres du projet (⚙) → Général → Vos applications → </> Web** → enregistrez l'app « AutoDiag Web » → copiez l'objet `firebaseConfig`.

## Étape 2 — Frontend : `frontend/.env`

Copiez `frontend/.env.example` vers `frontend/.env` puis renseignez (valeurs de `firebaseConfig`, **publiques** par conception) :

```env
VITE_API_BASE_URL=/api
VITE_AUTH_MODE=firebase
VITE_FIREBASE_API_KEY=AIza...
VITE_FIREBASE_AUTH_DOMAIN=votre-projet.firebaseapp.com
VITE_FIREBASE_PROJECT_ID=votre-projet
VITE_FIREBASE_APP_ID=1:123456789:web:abcdef
VITE_FIREBASE_MESSAGING_SENDER_ID=123456789
```

`VITE_API_KEY` n'est plus utilisé en mode `firebase`.

## Étape 3 — Backend : clé de compte de service (⚠ secret)

1. Console → ⚙ **Paramètres du projet → Comptes de service → Générer une nouvelle clé privée** → un fichier `.json` est téléchargé.
2. **Rangez-le HORS du dépôt**, par exemple `C:\secrets\autodiag-firebase.json`. **Ne le commitez jamais** (le `.gitignore` bloque les noms usuels, mais ne comptez pas dessus) et ne le copiez jamais dans `frontend/`.
3. Copiez `backend/.env.example` vers `backend/.env` :

```env
AUTH_MODE=firebase
FIREBASE_ENABLED=true
FIREBASE_PROJECT_ID=votre-projet
FIREBASE_CREDENTIALS_PATH=C:\secrets\autodiag-firebase.json
SECRET_KEY=<une longue valeur aléatoire>
# CIN_ENCRYPTION_KEY=<clé Fernet> (voir README)
CORS_ORIGINS=http://localhost:5173
```

4. Installer la dépendance (déjà dans `requirements.txt`) : `pip install -r requirements.txt` (venv activé).
5. Si une clé a fuité (capture, commit…) : console → Comptes de service → **supprimer la clé** et en générer une nouvelle.

## Étape 4 — Déployer les règles Firestore

Depuis la racine du projet (Node requis) :

```powershell
npm install -g firebase-tools
firebase login
copy .firebaserc.example .firebaserc      # puis remplacez your-firebase-project-id
firebase deploy --only firestore:rules,firestore:indexes
```

Alternative : collez le contenu de `firestore.rules` dans Console → Firestore → **Règles** → Publier.

## Étape 5 — Démarrer et créer le premier administrateur

```powershell
# terminal 1
cd backend ; .\.venv\Scripts\Activate.ps1 ; uvicorn app.main:app --reload
# terminal 2
cd frontend ; npm install ; npm run dev
```

1. Ouvrez <http://localhost:5173> → **Create one** → inscrivez-vous (écran « Awaiting approval »).
2. Le premier admin ne peut pas s'approuver lui-même depuis l'interface : dans un 3ᵉ terminal,
   ```powershell
   cd backend ; .\.venv\Scripts\Activate.ps1
   python ..\scripts\set_admin.py --email vous@exemple.com
   ```
3. Dans l'app, cliquez **Check again** (ou reconnectez-vous) : le menu **Users** apparaît. Approuvez ensuite les autres comptes.
4. Vérification : `http://127.0.0.1:8000/api/health` → `"auth_mode":"firebase"`, `"firebase":"configured"`.
   (*configured* = identifiants chargés ; cela ne prouve pas un aller-retour réussi — l'inscription/connexion le prouve.)

## Tests de bout en bout à faire une fois connecté

- Inscription → écran « Awaiting approval », l'API répond `403 account_pending`.
- Approbation par l'admin → accès au tableau de bord.
- Deux techniciens : chacun ne voit **que** ses véhicules/diagnostics ; l'URL d'un objet de l'autre donne **404**.
- Rapport PDF : un autre technicien reçoit 404 ; l'admin y accède ; `/verify/<code>` fonctionne sans connexion et sans donnée personnelle.
- Désactiver un utilisateur depuis **Users** : sa session est révoquée (≤ 30 s, voir `FIREBASE_TOKEN_CACHE_SECONDS`).
- Console → Firestore : documents présents, **aucun CIN complet**, ni numéro de carte grise, ni VIN.

## Tests automatiques

| Quoi | Commande | Ce que ça prouve |
|---|---|---|
| Backend (71 tests) | `cd backend ; pytest` | Jetons, rôles, statut pending, propriété (404), PDF/QR, vérification publique sans PII, miroir sans champs sensibles, migration de colonnes. Utilise un faux fournisseur d'identité en mémoire (aucun réseau). |
| Frontend (27 tests) | `cd frontend ; npm test` | Inscription, connexion, déconnexion, reset, routes protégées, rôles, en-tête Bearer, retry 401 (SDK Firebase simulé). |
| Règles Firestore | `cd firestore-tests ; npm install ; npm test` | Lecture propriétaire/admin, écritures client refusées. **Nécessite Java et le téléchargement de l'émulateur** ; ces tests n'ont pas pu être exécutés dans l'environnement de développement (téléchargement bloqué) : lancez-les chez vous avant de déployer en production. |

## Limites connues / à faire avant la production

- Les tests n'ont pas été exécutés contre un vrai projet Firebase (aucune clé fournie) : le contrat de l'Admin SDK est vérifié par simulation d'erreurs, pas par appel réseau réel.
- Révocation : un jeton révoqué reste valable jusqu'à `FIREBASE_TOKEN_CACHE_SECONDS` (30 s) à cause du cache.
- Pas de limitation de débit sur `/api/auth/session` ni anti-bot (activez **App Check** / reCAPTCHA côté Firebase pour la production).
- `email_verified` n'est pas exigé : l'approbation par un administrateur sert de contrôle d'accès.
- Migrations : colonnes `owner_uid` ajoutées au démarrage ; adoptez Alembic pour la suite.
- Les enregistrements créés avant Firebase (ou le seed DEMO) n'ont pas de propriétaire : **visibles des admins uniquement**.
- L'IA reste une démo à règles ; les données sont simulées (inchangé).
