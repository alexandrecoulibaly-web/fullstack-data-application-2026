# Plan d'implémentation — Avis sur les prêts terminés

**Fiche** : [fiche.md](../avis-prets-termines/fiche.md)  
**Statut** : validé

## 1. Rappel du périmètre

- User stories du MVP : US-01, US-02 et US-03.
- Le plan ne livre que la clôture explicite, le dépôt d'un avis unique et immuable, puis la consultation des avis et de leurs agrégats.
- Hors MVP : modification ou suppression d'un avis, clôture automatique, réponses des propriétaires et tableau de bord de métriques.
- `closed_at` et `created_at` rendent mesurables la période de clôture et le délai de dépôt; aucun objectif chiffré ni écran de suivi n'est ajouté.

## 2. Décisions retenues

- La clôture explicite par le propriétaire est le prérequis fonctionnel et constitue la première étape.
- Ajouter `POST /reservations/{reservation_id}/complete`; garder la route de réservation existante pour l'annulation.
- Ajouter `POST /reservations/{reservation_id}/reviews` pour le dépôt et `GET /items/{item_id}/reviews` pour la lecture publique.
- Un avis appartient à une réservation. L'auteur est déterminé par le `borrower` de la réservation, jamais par un identifiant fourni par le client.
- Une réservation n'a qu'un avis, immuable après dépôt. La note est un entier strict de 1 à 5; le commentaire est facultatif et limité à 500 caractères.
- Afficher le `display_name` public de l'emprunteur, sans son adresse courriel ni son identifiant.
- L'annonce stocke le nombre d'avis, le total des notes et la moyenne affichée. Les agrégats sont mis à jour dans la même transaction que le dépôt; la moyenne est arrondie à une décimale, moitié vers le haut.
- Verrouiller la réservation pendant la vérification d'unicité et l'annonce pendant la mise à jour des agrégats (`SELECT ... FOR UPDATE`), en plus des contraintes en base.
- Ne pas modifier les réservations existantes. Les réservations déjà `terminee` restent évaluables; celles sans `closed_at` ne sont pas incluses dans les mesures historiques par période.
- Codes HTTP : `201` pour le dépôt, `401` sans authentification, `403` pour un rôle non autorisé, `404` pour une ressource absente, `409` pour un conflit métier et `422` pour une note ou un commentaire invalide.

## 3. Étapes

Les commandes sont lancées depuis `gearshare/`. L'ordre est base → règles métier/API → frontend. Chaque étape est livrable et vérifiable après les précédentes; aucune ne dépend d'un changement prévu dans une étape suivante.

### Étape 1 — Clôturer une réservation et poser le socle de persistance

- **Objectif** : livrer d'abord la clôture propriétaire, prérequis au dépôt d'un avis, avec les données nécessaires déjà migrées.
- **Fichiers touchés** :
  - `backend/app/models/avis.py` (nouveau)
  - `backend/app/models/item.py`
  - `backend/app/models/reservation.py`
  - `backend/app/models/__init__.py`
  - `backend/alembic/env.py`
  - `backend/alembic/versions/<revision>_avis_prets_termines.py` (nouveau)
  - `backend/app/repositories/reservation.py`
  - `backend/app/services/reservation.py`
  - `backend/app/routers/reservations.py`
  - `backend/tests/test_avis_schema.py` (nouveau)
  - `backend/tests/test_reservation_closure.py` (nouveau)
- **Changements** :
  - Commencer par la migration de base : créer explicitement la table PostgreSQL `avis`, avec `reservation_id` non nul et `UNIQUE`, `note` entier non nul avec `CHECK (note BETWEEN 1 AND 5)`, `commentaire` nullable de longueur maximale 500 et `created_at`.
  - Ajouter `closed_at` nullable à `Reservation` et les agrégats `avis_count` (défaut 0), `avis_total_notes` (défaut 0) et `avis_average` (nullable) à `Item`. Ne modifier aucun statut ni inventer de date pour les lignes existantes.
  - Importer le modèle pour Alembic. Écrire le `downgrade` qui supprime `avis`, ses contraintes/index éventuels, puis les colonnes d'agrégat et `closed_at`.
  - Ensuite, ajouter `ReservationService.complete` et `POST /reservations/{reservation_id}/complete`, protégé par `CurrentUser`. Vérifier le propriétaire depuis l'annonce et l'état actif; enregistrer `statut="terminee"` et `closed_at`.
  - Retourner `404` si la réservation n'existe pas, `403` si l'utilisateur n'est pas propriétaire, `409` si elle n'est plus active et `401` si l'utilisateur n'est pas connecté.
- **Tests à écrire** :
  - `test_avis_migration_creates_table_with_unique_reservation_and_note_check` : la migration crée `avis`, l'unicité de la réservation et la contrainte de note; le `downgrade` supprime ces éléments.
  - `test_ac_01_1_closes_active_reservation_for_item_owner` : statut terminé et date de clôture définie.
  - `test_ac_01_2_rejects_non_owner_without_changing_reservation` : `403`, statut toujours actif.
  - `test_ac_01_3_rejects_missing_or_non_active_reservation` : `404` ou `409`, sans changement d'état.
  - `test_ac_01_4_requires_authentication_to_complete_reservation` : `401`.
- **Critères d'acceptation couverts** : AC-01.1, AC-01.2, AC-01.3, AC-01.4.
- **Vérification** :

  ```bash
  docker compose run --rm migrate alembic upgrade head
  docker compose run --rm backend pytest tests/test_avis_schema.py tests/test_reservation_closure.py
  docker compose run --rm migrate alembic downgrade -1
  docker compose run --rm migrate alembic upgrade head
  ```

  Effectuer le cycle de migration sur une base jetable; la suite de tests vérifie le schéma et la clôture.

### Étape 2 — Déposer un avis unique sur une réservation terminée

- **Objectif** : appliquer toutes les règles d'autorisation, d'unicité et de validation du dépôt d'avis.
- **Fichiers touchés** :
  - `backend/app/schemas/avis.py` (nouveau)
  - `backend/app/repositories/avis.py` (nouveau)
  - `backend/app/services/avis.py` (nouveau)
  - `backend/app/routers/avis.py` (nouveau)
  - `backend/app/main.py`
  - `backend/tests/test_avis.py` (nouveau)
- **Changements** :
  - Ajouter `POST /reservations/{reservation_id}/reviews`, protégé par `CurrentUser`, qui accepte une note entière stricte de 1 à 5 et un commentaire facultatif de 500 caractères maximum.
  - Déduire l'auteur de la réservation; exiger que ce soit l'emprunteur et que le statut soit `terminee`. Refuser les réservations absentes, actives/annulées, un auteur différent et tout doublon.
  - Verrouiller la réservation avant le contrôle d'unicité; garder la contrainte `UNIQUE` en base comme garantie.
  - Mettre à jour `avis_count`, `avis_total_notes` et `avis_average` dans la même transaction que l'avis, en verrouillant l'annonce. Enregistrer `created_at`; retourner `201`.
  - Ne fournir ni route de modification ni route de suppression dans le MVP.
- **Tests à écrire** :
  - `test_ac_02_1_borrower_submits_one_immutable_review_for_completed_reservation` : dépôt réussi avec ou sans commentaire; l'avis ne peut pas être modifié.
  - `test_ac_02_2_rejects_review_for_active_or_cancelled_reservation` : dépôt refusé, aucun avis créé.
  - `test_ac_02_3_rejects_review_from_non_borrower` : accès refusé.
  - `test_ac_02_4_rejects_duplicate_review_without_changing_original` : conflit et avis initial inchangé.
  - `test_ac_02_5_rejects_non_integer_or_out_of_range_rating` : note fractionnaire ou hors de 1 à 5 refusée.
  - `test_ac_02_6_rejects_missing_reservation_or_anonymous_review` : `404` pour la réservation absente et `401` sans authentification.
- **Critères d'acceptation couverts** : AC-02.1, AC-02.2, AC-02.3, AC-02.4, AC-02.5, AC-02.6.
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_avis.py
  ```

### Étape 3 — Consulter les avis publics d'une annonce

- **Objectif** : exposer les avis individuels et l'agrégat sans authentification et traiter explicitement les annonces sans avis ou absentes.
- **Fichiers touchés** :
  - `backend/app/schemas/avis.py`
  - `backend/app/repositories/avis.py`
  - `backend/app/services/avis.py`
  - `backend/app/routers/avis.py`
  - `backend/tests/test_avis.py`
- **Changements** :
  - Ajouter `GET /items/{item_id}/reviews`, public, qui renvoie le nombre, la moyenne nullable et les notes, commentaires, dates et `display_name` publics des auteurs.
  - Inclure le `reservation_id` pour que l'interface puisse identifier les avis déjà déposés; ne pas exposer l'adresse courriel ni l'identifiant de l'emprunteur.
  - Vérifier l'existence de l'annonce avant la lecture et renvoyer `404` si elle est absente.
  - Pour une annonce sans avis, renvoyer une liste vide, un nombre égal à 0 et une moyenne `null`. Pour une annonce avec avis, renvoyer la moyenne persistée à une décimale.
  - Charger les avis de façon groupée et dans un ordre stable, sans requête par avis.
- **Tests à écrire** :
  - `test_ac_03_1_public_item_reviews_include_average_count_and_individual_reviews` : avis consultables sans authentification.
  - `test_ac_03_2_item_without_reviews_has_empty_list_and_null_average` : aucun avis ni moyenne fictive.
  - `test_ac_03_3_reviews_for_missing_item_return_not_found` : `404`.
- **Critères d'acceptation couverts** : AC-03.1, AC-03.2, AC-03.3.
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_avis.py
  ```

### Étape 4 — Intégrer le parcours MVP dans le frontend

- **Objectif** : permettre au propriétaire de clôturer, à l'emprunteur éligible de déposer son avis, et à tout visiteur de consulter les avis.
- **Fichiers touchés** :
  - `frontend/app/api_client.py`
  - `frontend/app/routers/reservations.py`
  - `frontend/app/routers/items.py`
  - `frontend/app/templates/items/detail.html`
  - `frontend/tests/test_avis_flow.py` (nouveau)
- **Changements** :
  - Ajouter au client API les appels de clôture, de dépôt, de lecture des avis et de `/auth/me`; transmettre le jeton aux seules opérations protégées.
  - Sur le détail d'annonce, récupérer les avis publiquement et, si un jeton est présent, le profil authentifié et les réservations nécessaires à l'affichage des actions.
  - Afficher l'action de clôture uniquement au propriétaire pour une réservation active; afficher le formulaire de note/commentaire uniquement à l'emprunteur d'une réservation terminée sans avis.
  - Afficher pour tous la moyenne, le nombre, les notes, les commentaires et le nom public. Pour une annonce sans avis, indiquer l'absence d'avis sans afficher de moyenne fictive.
  - Limiter le formulaire à une note entière de 1 à 5 et à un commentaire de 500 caractères. Après une action réussie, rediriger vers le détail; laisser les erreurs API visibles selon les conventions existantes.
- **Tests à écrire** :
  - `test_ac_01_1_owner_can_complete_from_item_detail` et `test_ac_01_2_non_owner_cannot_complete_from_item_detail` : action affichée selon le propriétaire; l'autorisation reste aussi vérifiée côté backend.
  - `test_ac_02_1_borrower_can_review_completed_reservation_once` : formulaire réservé à l'emprunteur éligible.
  - `test_ac_03_1_item_detail_renders_review_summary_and_comments` : lecture publique des avis sur l'annonce.
  - `test_ac_03_2_item_detail_renders_empty_review_state` : absence d'avis signalée sans moyenne fictive.
- **Critères d'acceptation couverts** : parcours interface des AC-01.1, AC-01.2, AC-02.1, AC-03.1 et AC-03.2; les refus métier et les autres variantes sont testés aux étapes précédentes.
- **Vérification** :

  ```bash
  docker compose run --rm -v .\frontend\tests:/code/tests frontend python -m unittest discover -s tests -v
  ```

  À exécuter depuis `gearshare/frontend/`.

## 4. Traçabilité critères → tests

| Critère | Test | Étape |
|---|---|---:|
| AC-01.1 | `test_ac_01_1_closes_active_reservation_for_item_owner`; `test_ac_01_1_owner_can_complete_from_item_detail` | 1, 4 |
| AC-01.2 | `test_ac_01_2_rejects_non_owner_without_changing_reservation`; `test_ac_01_2_non_owner_cannot_complete_from_item_detail` | 1, 4 |
| AC-01.3 | `test_ac_01_3_rejects_missing_or_non_active_reservation` | 1 |
| AC-01.4 | `test_ac_01_4_requires_authentication_to_complete_reservation` | 1 |
| AC-02.1 | `test_ac_02_1_borrower_submits_one_immutable_review_for_completed_reservation`; `test_ac_02_1_borrower_can_review_completed_reservation_once` | 2, 4 |
| AC-02.2 | `test_ac_02_2_rejects_review_for_active_or_cancelled_reservation` | 2 |
| AC-02.3 | `test_ac_02_3_rejects_review_from_non_borrower` | 2 |
| AC-02.4 | `test_ac_02_4_rejects_duplicate_review_without_changing_original` | 2 |
| AC-02.5 | `test_ac_02_5_rejects_non_integer_or_out_of_range_rating` | 2 |
| AC-02.6 | `test_ac_02_6_rejects_missing_reservation_or_anonymous_review` | 2 |
| AC-03.1 | `test_ac_03_1_public_item_reviews_include_average_count_and_individual_reviews`; `test_ac_03_1_item_detail_renders_review_summary_and_comments` | 3, 4 |
| AC-03.2 | `test_ac_03_2_item_without_reviews_has_empty_list_and_null_average`; `test_ac_03_2_item_detail_renders_empty_review_state` | 3, 4 |
| AC-03.3 | `test_ac_03_3_reviews_for_missing_item_return_not_found` | 3 |

## 5. Migration et retour arrière

- La migration crée `avis` avec la contrainte `UNIQUE` sur `reservation_id` et le `CHECK` sur `note`; son `downgrade` supprime explicitement la table, ses contraintes/index et les colonnes ajoutées à `items` et `reservations`.
- Les réservations existantes restent en place et gardent leur statut. Les compteurs existants sont initialisés à 0, la moyenne à `null`; aucune date de clôture n'est inventée.
- Un `downgrade` après le dépôt d'avis supprime les avis et agrégats de façon irréversible. L'exécuter seulement sur une base jetable pendant la vérification, ou après sauvegarde et accord explicite en environnement avec données.

## 6. Recette manuelle

1. Sur un environnement de test, appliquer la migration et vérifier qu'une réservation existante conserve son statut.
2. Créer une réservation avec un compte emprunteur et un compte propriétaire distinct.
3. Comme propriétaire, clôturer la réservation active; vérifier que son statut devient terminé. Tenter la clôture avec un autre compte et vérifier le refus.
4. Comme emprunteur, déposer une note entière de 1 à 5 avec et sans commentaire; vérifier qu'un deuxième avis est refusé et que le propriétaire ne peut pas déposer l'avis à sa place.
5. Se déconnecter et consulter l'annonce; vérifier la moyenne arrondie à une décimale, le nombre, les notes, les commentaires et le nom public.
6. Consulter une annonce sans avis et vérifier l'état vide sans moyenne fictive; consulter une annonce inexistante et vérifier la réponse `404`.
