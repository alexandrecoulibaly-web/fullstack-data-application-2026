# GearShare

## Stack et arborescence
- Backend FastAPI/Python, PostgreSQL 16, SQLAlchemy et Alembic ; frontend FastAPI/HTMX/Jinja.
- `gearshare/backend/app/` : API FastAPI.
- `gearshare/backend/app/routers/` : routes HTTP uniquement.
- `gearshare/backend/app/services/` : logique métier et autorisation.
- `gearshare/backend/app/repositories/` : accès aux données.
- `gearshare/backend/app/models/` : modèles SQLAlchemy.
- `gearshare/backend/app/schemas/` : validation Pydantic.
- `gearshare/frontend/app/` : routes, templates et client API.
- `gearshare/backend/tests/` : tests pytest backend.
- `gearshare/docs/` : documentation projet, analyses techniques, fiches et plans d'implémentation.
  - `gearshare/docs/cas-tests-chevauchement.md` : cas de test pour les chevauchements.
  - `gearshare/docs/choix-migrations.md` : décisions sur les migrations de base de données.
  - `gearshare/docs/review-couches.md` : revue de l'organisation des couches.
  - `gearshare/docs/review-migrations.md` : revue des migrations.
  - `gearshare/docs/security.md` : exigences et analyse de sécurité.
  - `gearshare/docs/features/accref/` : fiche et plan de la fonctionnalité d'accès refusé.
  - `gearshare/docs/features/avis/` : plan de la fonctionnalité des avis.
  - `gearshare/docs/features/avis-prets-termines/` : fiche de la fonctionnalité des avis sur les prêts terminés.
  - `gearshare/docs/features/favoris/` : fiche et plan de la fonctionnalité des favoris.
  - `gearshare/docs/templates/` : modèles de fiche fonctionnelle et de plan d'implémentation.
- `gearshare/processus-agentic/PROMPTS.md` : specs et traces de prompts.

## Commandes
Depuis `gearshare/` :
- Démarrer : `docker compose up --build`
- Tests : `docker compose run --rm backend pytest`
- Test ciblé : `docker compose run --rm backend pytest -k "<nom>"`
- Nouvelle migration : `docker compose run --rm migrate alembic revision --autogenerate -m "description"`
- Appliquer : `docker compose run --rm migrate alembic upgrade head`
- Annuler une migration : `docker compose run --rm migrate alembic downgrade -1`

## Conventions
- La validation externe appartient aux schémas Pydantic ; les règles métier appartiennent aux services.
- Les routers ne contiennent pas de logique métier.
- `404` pour une ressource absente, `403` pour une violation de droit, `409` pour un conflit métier,
  `400` pour une donnée invalide métier, `201` pour une création réussie.
- Nommer les tests d'acceptation `test_ac_<story>_<critère>_<comportement>`.
- Les migrations portent des contraintes nommées (`UNIQUE`, `CHECK`, clé étrangère).
- Les commits de feature citent l'étape du plan implémentée.

## Interdits
- Aucun secret, mot de passe ou jeton dans le code ou les migrations.
- Ne jamais modifier une migration déjà appliquée : ajouter une nouvelle migration réversible.
- Ne jamais lire l'identité dans le corps d'une requête ; utiliser l'utilisateur issu du jeton.
- Ne jamais contourner les protections de propriété ou utiliser un identifiant d'utilisateur fourni par le client.