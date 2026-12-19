# Plan d'implémentation — Acceptation des réservations et identification des profils

**Fiche** : [fiche.md](fiche.md)
**Statut** : validé

## 1. Rappel du périmètre

- User stories couvertes par ce plan : US-01, US-02 et US-03.
- Le MVP couvre la création d'une demande en attente, les décisions explicites du propriétaire,
  la vérification des chevauchements confirmés au moment de l'acceptation et l'identification des
  utilisateurs dans les vues autorisées.
- Hors plan : téléversement d'images, notifications, contre-propositions et statistiques.
- Décision confirmée par la fiche : plusieurs demandes en attente peuvent se chevaucher; elles ne
  réservent pas le créneau tant qu'elles ne sont pas acceptées. La création refuse les
  chevauchements déjà confirmés et l'acceptation refait ce contrôle.

## 2. Décisions retenues

- Conserver `active` comme valeur interne d'une réservation confirmée pour préserver les
  réservations et les règles existantes; afficher « Confirmée » dans l'interface. Ajouter
  `en_attente` et `refusee` aux états autorisés. Les états `annulee` et `terminee` restent
  inchangés.
- Les nouvelles réservations sont créées en `en_attente`; les réservations existantes `active`
  restent confirmées après migration.
- Ajouter `POST /reservations/{reservation_id}/accept` et
  `POST /reservations/{reservation_id}/reject`. Les deux actions ne s'appliquent qu'à une demande
  en attente et sont réservées au propriétaire de l'objet.
- Vérifier les chevauchements avec les seules réservations `active`, avec les mêmes bornes
  exclusives que la règle existante (`date_debut < autre.date_fin` et `date_fin > autre.date_debut`).
  Sérialiser les décisions concurrentes en verrouillant l'objet avant la vérification et le
  changement de statut.
- Dériver `borrower_id` uniquement de l'utilisateur authentifié. N'exposer le nom d'affichage et
  l'icône qu'au propriétaire de l'objet et à l'emprunteur concerné; ne jamais retourner le courriel
  dans les réponses utilisées pour présenter les réservations.
- Pour le MVP, générer une icône simple à partir de la première initiale du `display_name`, sans
  champ de base de données ni téléversement. Échapper le nom comme tout contenu de template.
- Réponses : `201` à la création; `200` pour acceptation/refus; `401` sans authentification,
  `403` sans droit, `404` si absent, `409` pour un chevauchement ou une transition impossible,
  `422` pour dates invalides.
- Les choix de la section 7 de la fiche sont actés : initiale du nom, demandes en attente
  chevauchantes autorisées, identité réservée au propriétaire et à l'emprunteur concernés, et
  `active` conservé en base pour une réservation confirmée.
- La possibilité de soumettre à nouveau une demande refusée et l'affichage d'un historique ne sont
  pas définis par les critères du MVP; aucun flux supplémentaire ne sera ajouté sans décision.
  Les libellés d'état listés à l'étape 3 sont des propositions à confirmer avant l'implémentation
  du frontend.

## 3. Étapes

Toutes les commandes sont lancées depuis `gearshare/`.

### Étape 1 — Ajouter les états et les transitions métier

- **Objectif** : rendre possibles les demandes en attente, l'acceptation exclusive et le refus
  avec un stockage cohérent.
- **Fichiers touchés** :
  - `backend/app/models/reservation.py`
  - `backend/alembic/versions/<revision>_demandes_reservation.py` (nouveau)
  - `backend/app/repositories/reservation.py`
  - `backend/app/repositories/item.py`
  - `backend/app/services/reservation.py`
  - `backend/tests/test_reservation_requests.py` (nouveau)
- **Changements** :
  - Créer une migration réversible qui remplace la contrainte nommée `statut_valide` par une
    contrainte autorisant `en_attente`, `active`, `refusee`, `annulee` et `terminee`. Ne pas
    modifier les statuts déjà présents.
  - Protéger le retour arrière : avant de rétablir l'ancienne contrainte, convertir explicitement
    les nouvelles demandes `en_attente` et `refusee` en `annulee`, ou refuser le downgrade tant
    qu'elles existent. Ne pas supprimer de réservation.
  - Faire créer les réservations en `en_attente`; conserver le contrôle des dates et du conflit
    avec les réservations `active` existant à la création.
  - Ajouter au service les transitions `en_attente` vers `active` ou `refusee`. Refuser les
    décisions sur un autre état, et vérifier que l'utilisateur est propriétaire de l'objet.
  - À l'acceptation, verrouiller l'objet, puis contrôler à nouveau l'absence de chevauchement
    avec une réservation `active` avant de confirmer. Une demande en conflit reste en attente.
- **Tests à écrire** :
  - `test_ac_01_1_creates_pending_reservation_for_authenticated_borrower` : statut initial et
    identité emprunteur issus de l'utilisateur connecté.
  - `test_ac_01_2_rejects_anonymous_invalid_or_missing_item_request` : refus sans création.
  - `test_ac_01_3_rejects_request_overlapping_confirmed_reservation` : conflit et données
    inchangées.
  - `test_ac_01_4_allows_overlapping_pending_requests` : deux demandes en attente peuvent exister.
  - `test_ac_02_1_owner_accepts_pending_reservation_without_overlap` : statut `active`.
  - `test_ac_02_2_rejects_acceptance_when_confirmed_reservation_overlaps` : conflit et statut
    `en_attente` conservé.
  - `test_ac_02_3_concurrent_overlapping_acceptances_confirm_at_most_one` : une seule demande
    chevauchante devient `active`.
  - `test_ac_02_4_owner_rejects_pending_reservation` : statut `refusee`.
  - `test_ac_02_5_non_owner_cannot_decide_reservation` et
    `test_ac_02_6_rejects_missing_or_already_decided_reservation` : droits et transitions invalides.
- **Critères d'acceptation couverts** : AC-01.1 à AC-01.4, AC-02.1 à AC-02.6 (règles métier et
  persistance).
- **Vérification** :

  ```bash
  docker compose run --rm migrate alembic upgrade head
  docker compose run --rm backend pytest tests/test_reservation_requests.py
  ```

### Étape 2 — Exposer les décisions et sécuriser la lecture des réservations

- **Objectif** : exposer les actions du propriétaire et ne révéler les réservations qu'aux
  personnes concernées.
- **Fichiers touchés** :
  - `backend/app/schemas/reservation.py`
  - `backend/app/routers/reservations.py`
  - `backend/app/services/reservation.py`
  - `backend/app/repositories/reservation.py`
  - `backend/tests/test_reservation_requests.py`
- **Changements** :
  - Ajouter les deux routes d'acceptation et de refus qui appellent le service; ne pas recevoir
    d'identifiant de propriétaire ou d'emprunteur dans le corps de la requête.
  - Restreindre la liste des réservations d'un objet à son propriétaire et aux emprunteurs de
    leurs propres réservations. Restreindre la lecture d'une réservation individuelle à son
    propriétaire et à son emprunteur; retourner une erreur cohérente sans révéler l'identité des
    autres emprunteurs.
  - Inclure le nom d'affichage public de l'emprunteur dans les réponses autorisées; exclure le
    courriel et les champs privés.
  - Garder des erreurs explicites et cohérentes : `401`, `403` ou `404` selon les conventions de
    sécurité existantes, et `409` pour un état ou un créneau incompatible.
- **Tests à écrire** :
  - `test_ac_02_1_owner_accepts_pending_reservation_via_api` et
    `test_ac_02_4_owner_rejects_pending_reservation_via_api`.
  - `test_ac_02_5_non_owner_and_anonymous_decisions_are_rejected`.
  - `test_ac_02_6_missing_and_non_pending_decisions_return_explicit_errors`.
  - `test_ac_03_2_owner_and_borrower_can_read_reservation_identity`.
  - `test_ac_03_3_unrelated_user_cannot_read_reservation_or_borrower_identity`.
  - `test_reservation_response_never_exposes_borrower_email`.
- **Critères d'acceptation couverts** : AC-02.1 à AC-02.6 et AC-03.2 à AC-03.4 côté API.
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_reservation_requests.py
  ```

### Étape 3 — Ajouter les actions et l'identification dans le frontend

- **Objectif** : permettre aux deux rôles de suivre le cycle de réservation et d'identifier les
  profils dans les vues autorisées.
- **Fichiers touchés** :
  - `frontend/app/api_client.py`
  - `frontend/app/routers/reservations.py`
  - `frontend/app/routers/items.py`
  - `frontend/app/templating.py`
  - `frontend/app/templates/base.html`
  - `frontend/app/templates/items/detail.html`
  - `frontend/static/style.css`
  - `frontend/tests/test_reservation_requests.py` (nouveau)
- **Changements** :
  - Ajouter au client API les appels d'acceptation et de refus.
  - Présenter les libellés `En attente`, `Confirmée`, `Refusée`, `Annulée` et `Terminée` sans
    afficher les codes internes.
  - Afficher les actions Accepter et Refuser uniquement au propriétaire pour une demande en
    attente; afficher l'état de sa demande à l'emprunteur. Après chaque action, rediriger vers la
    page de l'objet avec un message de succès; rendre les conflits et erreurs visibles.
  - Ajouter une icône accessible, générée par initiale, et le nom affiché dans la navigation après
    connexion et auprès des demandes visibles. N'afficher ni courriel ni réservations appartenant à
    des tiers.
  - Si la génération d'initiale rencontre un nom vide après normalisation, afficher une icône
    générique sans exposer de donnée supplémentaire.
- **Tests à écrire** :
  - `test_ac_03_1_authenticated_navigation_shows_profile_icon_and_display_name`.
  - `test_owner_can_accept_or_reject_pending_request_from_item_detail`.
  - `test_borrower_sees_pending_and_decided_status_without_owner_actions`.
  - `test_unrelated_user_does_not_see_reservation_identity`.
  - `test_ac_02_2_acceptance_conflict_is_shown_without_success_redirect`.
- **Critères d'acceptation couverts** : AC-02.1, AC-02.2, AC-02.4 et AC-03.1 à AC-03.4 côté
  interface; les refus métier et la concurrence sont couverts aux étapes précédentes.
- **Vérification** :

  ```bash
  docker compose run --rm -v .\frontend\tests:/code/tests frontend python -m unittest discover -s tests -v
  ```

  À exécuter depuis `gearshare/frontend/`.

## 4. Traçabilité critères → tests

| Critère | Test | Étape |
|---|---|---:|
| AC-01.1 | `test_ac_01_1_creates_pending_reservation_for_authenticated_borrower` | 1 |
| AC-01.2 | `test_ac_01_2_rejects_anonymous_invalid_or_missing_item_request` | 1 |
| AC-01.3 | `test_ac_01_3_rejects_request_overlapping_confirmed_reservation` | 1 |
| AC-01.4 | `test_ac_01_4_allows_overlapping_pending_requests` | 1 |
| AC-02.1 | `test_ac_02_1_owner_accepts_pending_reservation_without_overlap`; `test_ac_02_1_owner_accepts_pending_reservation_via_api`; `test_owner_can_accept_or_reject_pending_request_from_item_detail` | 1, 2, 3 |
| AC-02.2 | `test_ac_02_2_rejects_acceptance_when_confirmed_reservation_overlaps`; `test_ac_02_2_acceptance_conflict_is_shown_without_success_redirect` | 1, 3 |
| AC-02.3 | `test_ac_02_3_concurrent_overlapping_acceptances_confirm_at_most_one` | 1 |
| AC-02.4 | `test_ac_02_4_owner_rejects_pending_reservation`; `test_ac_02_4_owner_rejects_pending_reservation_via_api`; `test_owner_can_accept_or_reject_pending_request_from_item_detail` | 1, 2, 3 |
| AC-02.5 | `test_ac_02_5_non_owner_cannot_decide_reservation`; `test_ac_02_5_non_owner_and_anonymous_decisions_are_rejected` | 1, 2 |
| AC-02.6 | `test_ac_02_6_rejects_missing_or_already_decided_reservation`; `test_ac_02_6_missing_and_non_pending_decisions_return_explicit_errors` | 1, 2 |
| AC-03.1 | `test_ac_03_1_authenticated_navigation_shows_profile_icon_and_display_name` | 3 |
| AC-03.2 | `test_ac_03_2_owner_and_borrower_can_read_reservation_identity`; `test_borrower_sees_pending_and_decided_status_without_owner_actions` | 2, 3 |
| AC-03.3 | `test_ac_03_3_unrelated_user_cannot_read_reservation_or_borrower_identity`; `test_unrelated_user_does_not_see_reservation_identity` | 2, 3 |
| AC-03.4 | `test_reservation_response_never_exposes_borrower_email`; `test_ac_03_1_authenticated_navigation_shows_profile_icon_and_display_name` | 2, 3 |

## 5. Migration et retour arrière

- La migration remplace la contrainte de statut pour inclure `en_attente` et `refusee`. Son
  `downgrade` ne doit pas échouer silencieusement ni supprimer de lignes : avant de rétablir
  l'ancienne contrainte, convertir explicitement ces états en `annulee` ou bloquer le downgrade
  tant qu'il reste des réservations dans ces états.
- Les lignes existantes ne changent pas : `active` reste confirmé, et les statuts d'annulation et
  de clôture restent inchangés. Seules les demandes créées après mise en production commencent en
  attente.
- L'icône dérivée de `display_name` ne nécessite aucune migration ni stockage de fichier.
- Vérifier le `upgrade` et le `downgrade` sur une base jetable; avant tout retour arrière en
  environnement avec données, sauvegarder et faire valider explicitement la conversion des
  demandes en attente ou refusées.

## 6. Recette manuelle

1. Appliquer la migration et vérifier qu'une réservation `active` existante reste affichée comme
   confirmée.
2. Se connecter avec un emprunteur, envoyer une demande pour des dates libres et vérifier qu'elle
   apparaît en attente; envoyer une autre demande chevauchante et vérifier qu'elle n'est pas
   confirmée.
3. Se connecter avec le propriétaire, vérifier qu'il voit l'icône et le nom de l'emprunteur, puis
   refuser une demande et accepter l'autre.
4. Soumettre deux demandes qui se chevauchent et tenter de les accepter : la première acceptée
   devient confirmée; l'autre reste en attente avec un message de conflit.
5. Se connecter comme emprunteur et vérifier les états de ses demandes et l'absence d'actions de
   propriétaire. Vérifier qu'un autre compte ne voit pas ces demandes ni leurs identités.
6. Vérifier que la navigation affiche l'icône et le nom du compte connecté et qu'aucun écran de
   réservation ne révèle l'adresse courriel.
