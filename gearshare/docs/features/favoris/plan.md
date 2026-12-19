# Plan d'implémentation — Favoris d'annonces

> Plan brouillon à valider avant de laisser l'agent implémenter.

**Fiche** : [fiche.md](fiche.md)
**Statut** : validé

## 1. Rappel du périmètre

- User stories couvertes par ce plan : US-01, US-02 et US-03.
- Le MVP ajoute, liste et retire les favoris d'un utilisateur authentifié, puis expose ces actions dans l'interface des annonces.
- Hors plan : partage de liste, recommandations, notifications, pagination et métriques affichées.
- Une annonce indisponible reste dans la liste tant qu'elle existe. Les opérations portent sur l'utilisateur issu du jeton; aucun `user_id` ne vient du client.

## 2. Décisions retenues

- Utiliser une table `favorites` avec une clé primaire `id`, les colonnes `user_id`, `item_id` et `created_at`, et une contrainte unique nommée `uq_favorites_user_id_item_id`.
- Ajouter des clés étrangères de `favorites.user_id` vers `users.id` et de `favorites.item_id` vers `items.id`, avec suppression en cascade. Ajouter un index sur `item_id`; la contrainte unique couvre déjà les recherches commençant par `user_id`.
- Créer le modèle `Favorite` et ses relations depuis `User` et `Item`; une suppression de compte ou d'annonce ne doit pas laisser de favoris orphelins.
- Exposer `GET /favorites` (liste d'`ItemRead`), `POST /favorites/{item_id}` (création, `201`) et `DELETE /favorites/{item_id}` (`204`). Les trois routes exigent `CurrentUser`.
- Pour l'ajout, retourner `404` si l'annonce n'existe pas et `409` si le couple utilisateur-annonce existe déjà. Traiter aussi une violation concurrente de `uq_favorites_user_id_item_id` comme un conflit métier, sans intercepter largement les erreurs d'intégrité.
- Pour la suppression, filtrer par le couple `(user_id, item_id)` courant et retourner `404` si aucun favori correspondant n'existe. Ne jamais rechercher/supprimer par `item_id` seul.
- Retourner les annonces de l'utilisateur dans l'ordre `created_at` décroissant, puis identifiant de favori décroissant pour stabiliser les égalités. Charger l'annonce et son propriétaire en requête groupée.
- Réutiliser le client API unique du frontend. Ajouter la page `/favorites` et les formulaires d'ajout/retrait sur la liste et le détail; proposer les actions seulement lorsqu'un jeton est présent.
- Conserver la liste et l'état de disponibilité actuels après retrait; les erreurs restent visibles via les conventions frontend existantes.

## 3. Étapes

Les commandes sont lancées depuis `gearshare/`. Chaque étape doit rester vérifiable avant de passer à la suivante.

### Étape 1 — Ajouter le modèle et la migration de favoris

- **Objectif** : créer le stockage des favoris et garantir en base l'unicité et l'intégrité de leurs relations.
- **Fichiers touchés** :
  - `backend/app/models/favorite.py` (nouveau)
  - `backend/app/models/user.py`
  - `backend/app/models/item.py`
  - `backend/app/models/__init__.py`
  - `backend/alembic/versions/<revision>_favorites.py` (nouveau, `down_revision` égal à `a1b2c3d4e5f6`)
  - `backend/tests/test_favorites_schema.py` (nouveau)
- **Changements** :
  - Définir `Favorite` avec `BigInteger` pour les identifiants, `created_at` avec `server_default=func.now()` et relations SQLAlchemy vers `User` et `Item`.
  - Ajouter la contrainte unique nommée `uq_favorites_user_id_item_id`, les clés étrangères avec `ondelete="CASCADE"` et un index nommé sur `item_id`.
  - Ajouter les relations inverses aux modèles `User` et `Item`, cohérentes avec les relations et cascades déjà utilisées.
  - Créer la migration après `a1b2c3d4e5f6`; son `downgrade` supprime l'index puis la table sans toucher aux utilisateurs ni aux annonces.
  - Vérifier la structure de la migration, l'unicité, les clés étrangères, les cascades définies et la réversibilité sur une base de test.
- **Tests à écrire** :
  - `test_favorites_migration_creates_unique_user_item_pair_and_foreign_keys` : vérifie la table, la contrainte unique et les clés étrangères.
  - `test_favorites_migration_downgrade_removes_only_favorites_objects` : vérifie que le retour arrière supprime la table et son index sans supprimer `users` ou `items`.
  - `test_favorites_unique_constraint_rejects_duplicate_user_item_pair` : vérifie qu'un couple utilisateur-annonce identique ne peut pas être inséré deux fois.
- **Critères d'acceptation couverts** : prérequis de persistance d'AC-01.1, AC-01.2, AC-02.1 et AC-03.1.
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_favorites_schema.py
  docker compose run --rm migrate alembic upgrade head
  docker compose run --rm migrate alembic downgrade -1
  docker compose run --rm migrate alembic upgrade head
  ```

  Effectuer le cycle de migration sur une base jetable.

### Étape 2 — Ajouter les opérations API et leurs règles d'accès

- **Objectif** : livrer l'ajout, la liste et le retrait des favoris, avec l'identité et le périmètre d'accès contrôlés côté serveur.
- **Fichiers touchés** :
  - `backend/app/repositories/favorite.py` (nouveau)
  - `backend/app/services/favorite.py` (nouveau)
  - `backend/app/routers/favorites.py` (nouveau)
  - `backend/app/main.py`
  - `backend/tests/test_favorites.py` (nouveau)
- **Changements** :
  - Ajouter un repository pour rechercher une annonce, vérifier un favori par `(user_id, item_id)`, créer/supprimer un favori et lister les annonces favorites d'un utilisateur avec leur propriétaire chargé.
  - Ajouter un service qui valide l'existence de l'annonce, applique les règles de doublon et de retrait, et reçoit `user_id` uniquement depuis `CurrentUser`.
  - Dans la création, vérifier le doublon puis s'appuyer sur la contrainte unique pour la garantie finale; traduire spécifiquement une violation de cette contrainte en `BusinessConflict` (`409`) afin de couvrir deux créations concurrentes.
  - Ajouter les routes `GET /favorites`, `POST /favorites/{item_id}` et `DELETE /favorites/{item_id}`. Ne pas ajouter de paramètre `user_id` ni accepter un identifiant utilisateur dans le corps.
  - Retourner une liste vide si l'utilisateur n'a aucun favori. Chaque entrée est une annonce au format `ItemRead`; l'ordre est récent d'abord et stable en cas d'égalité.
  - Retourner `401` sans authentification, `404` pour une annonce absente ou un favori absent de la liste courante, `409` pour un doublon et `201` pour une création réussie.
- **Tests à écrire** :
  - `test_ac_01_1_authenticated_user_can_favorite_existing_item` : crée un favori et retourne l'annonce au format prévu.
  - `test_ac_01_2_duplicate_favorite_returns_conflict_and_keeps_one_row` : le doublon retourne `409` sans créer une seconde ligne.
  - `test_ac_01_3_favorite_rejects_missing_item_and_anonymous_user` : retourne `404` ou `401`, sans insertion.
  - `test_ac_01_4_favorite_uses_authenticated_user_not_client_identity` : l'association est faite avec l'utilisateur courant et aucun identifiant client n'est utilisé.
  - `test_ac_02_1_favorites_list_contains_only_current_users_items_in_stable_order` : les favoris d'un autre utilisateur sont exclus et l'ordre est déterministe.
  - `test_ac_02_2_empty_favorites_list_returns_empty_array` : un utilisateur sans favori reçoit `[]`.
  - `test_ac_02_3_favorites_list_requires_authentication` : retourne `401` sans jeton.
  - `test_ac_03_1_user_can_remove_own_favorite_without_changing_item` : retourne `204`, supprime le lien et conserve l'annonce.
  - `test_ac_03_2_remove_missing_or_other_users_favorite_returns_not_found` : retourne `404` sans modifier les données de l'autre utilisateur.
  - `test_ac_03_3_remove_favorite_requires_authentication` : retourne `401` sans jeton.
- **Critères d'acceptation couverts** : AC-01.1 à AC-01.4, AC-02.1 à AC-02.4 et AC-03.1 à AC-03.3.
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_favorites.py tests/test_favorites_schema.py
  ```

### Étape 3 — Ajouter l'accès aux favoris dans le frontend

- **Objectif** : permettre à l'utilisateur connecté d'enregistrer, retrouver et retirer ses favoris depuis l'interface.
- **Fichiers touchés** :
  - `frontend/app/api_client.py`
  - `frontend/app/main.py`
  - `frontend/app/routers/items.py`
  - `frontend/app/routers/favorites.py` (nouveau)
  - `frontend/app/templates/items/list.html`
  - `frontend/app/templates/items/detail.html`
  - `frontend/app/templates/items/favorites.html` (nouveau)
  - `frontend/tests/test_favorites_flow.py` (nouveau)
- **Changements** :
  - Ajouter au client API les appels authentifiés pour lister, ajouter et retirer un favori. Aucun de ces appels ne transmet de `user_id`.
  - Ajouter la page `/favorites`, protégée par l'API backend, qui affiche les annonces reçues et un état vide explicite.
  - Sur `/items`, si un jeton est présent, récupérer les favoris de l'utilisateur pour signaler les annonces enregistrées; pour un visiteur anonyme, ne pas appeler l'endpoint protégé.
  - Sur le détail d'annonce, récupérer son état favori uniquement pour un utilisateur connecté.
  - Afficher des formulaires POST d'ajout ou de retrait selon l'état courant. Appliquer le modèle POST-redirect-GET et valider tout chemin de retour avec `safe_local_path`; une erreur API ne doit pas être présentée comme une réussite.
  - Ajouter un lien vers `/favorites` pour les utilisateurs connectés. Une session expirée suit la redirection de connexion existante; aucun accès à la liste d'un autre utilisateur n'est exposé par le frontend.
- **Tests à écrire** :
  - `test_api_client_uses_token_for_favorite_operations_without_user_id` : vérifie les chemins, le jeton et l'absence d'identifiant utilisateur dans les requêtes.
  - `test_item_list_shows_favorite_actions_only_for_authenticated_user` : les actions et l'état favori sont affichés après lecture des favoris uniquement lorsque l'utilisateur est connecté.
  - `test_item_detail_renders_add_or_remove_action_from_favorite_state` : le détail affiche la bonne action selon l'état renvoyé par l'API.
  - `test_favorites_page_renders_items_and_empty_state` : affiche les annonces favorites ou un message si la liste est vide.
  - `test_favorite_posts_redirect_to_safe_local_page_and_show_api_errors` : vérifie la redirection après succès et l'affichage d'un conflit ou d'une erreur sans faux succès.
  - `test_anonymous_favorites_page_redirects_to_login` : la page dédiée suit le traitement `401` existant.
- **Critères d'acceptation couverts** : parcours interface des AC-01.1, AC-02.1, AC-02.2, AC-03.1 et AC-03.2; les règles de sécurité et les cas d'erreur sont couverts par l'étape 2.
- **Vérification** :

  ```bash
  docker compose run --rm -v .\frontend\tests:/code/tests frontend python -m unittest discover -s tests -v
  ```

  À exécuter depuis `gearshare/frontend/`.

## 4. Traçabilité critères → tests

| Critère | Test | Étape |
|---|---|---:|
| AC-01.1 | `test_ac_01_1_authenticated_user_can_favorite_existing_item`; `test_item_list_shows_favorite_actions_only_for_authenticated_user` | 2, 3 |
| AC-01.2 | `test_ac_01_2_duplicate_favorite_returns_conflict_and_keeps_one_row` | 2 |
| AC-01.3 | `test_ac_01_3_favorite_rejects_missing_item_and_anonymous_user` | 2 |
| AC-01.4 | `test_ac_01_4_favorite_uses_authenticated_user_not_client_identity`; `test_api_client_uses_token_for_favorite_operations_without_user_id` | 2, 3 |
| AC-02.1 | `test_ac_02_1_favorites_list_contains_only_current_users_items_in_stable_order`; `test_favorites_page_renders_items_and_empty_state` | 2, 3 |
| AC-02.2 | `test_ac_02_2_empty_favorites_list_returns_empty_array`; `test_favorites_page_renders_items_and_empty_state` | 2, 3 |
| AC-02.3 | `test_ac_02_3_favorites_list_requires_authentication`; `test_anonymous_favorites_page_redirects_to_login` | 2, 3 |
| AC-02.4 | `test_ac_02_1_favorites_list_contains_only_current_users_items_in_stable_order` | 2 |
| AC-03.1 | `test_ac_03_1_user_can_remove_own_favorite_without_changing_item`; `test_item_detail_renders_add_or_remove_action_from_favorite_state` | 2, 3 |
| AC-03.2 | `test_ac_03_2_remove_missing_or_other_users_favorite_returns_not_found` | 2 |
| AC-03.3 | `test_ac_03_3_remove_favorite_requires_authentication` | 2 |

## 5. Migration et retour arrière

- La migration crée uniquement `favorites`, ses contraintes et son index; elle ne modifie ni ne supprime les lignes existantes de `users` ou `items`.
- Le `downgrade` supprime l'index puis la table. Les favoris créés après l'upgrade sont perdus au retour arrière; ne faire ce test que sur une base jetable ou après accord explicite et sauvegarde des données.
- Vérifier le `downgrade` puis le nouvel `upgrade` avant de déclarer l'étape livrée. Ne jamais modifier les migrations déjà appliquées.

## 6. Recette manuelle

1. Sur une base de test, appliquer la migration et vérifier qu'une annonce et un compte existants restent inchangés.
2. Créer deux comptes distincts et plusieurs annonces; connecter le premier compte et ajouter une annonce aux favoris.
3. Vérifier que l'annonce apparaît dans `/favorites`, que son état de disponibilité est conservé et que la page affiche un état vide pour le second compte.
4. Répéter l'ajout avec le premier compte et vérifier le conflit sans doublon; vérifier aussi le refus d'une annonce inexistante.
5. Se connecter avec le second compte et vérifier qu'il ne voit ni ne peut retirer le favori du premier compte.
6. Retirer le favori du premier compte; vérifier que l'entrée disparaît de sa liste mais que l'annonce reste disponible dans `/items`.
7. Tester les pages et formulaires sans connexion; vérifier la redirection vers la connexion pour la liste protégée et l'absence d'action d'ajout/retrait sur les annonces publiques.
