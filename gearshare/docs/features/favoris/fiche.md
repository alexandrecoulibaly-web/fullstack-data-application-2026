# Fiche feature — Favoris d'annonces

**Statut** : validée
**Auteurs** :
**Date** : 2026-12-18

## 1. Le problème

Un emprunteur qui repère une annonce intéressante ne peut pas la retrouver facilement plus tard. Il doit refaire sa recherche ou se souvenir de l'annonce.

- **Signal observé** : GearShare ne propose pas de liste personnelle d'annonces enregistrées.

## 2. L'hypothèse et la métrique

> Si les utilisateurs connectés peuvent enregistrer des annonces et consulter leur liste de favoris, alors ils pourront retrouver plus facilement le matériel qui les intéresse.

- **Métrique** : part des utilisateurs ayant au moins un favori et nombre de favoris créés par utilisateur, calculables à partir des données enregistrées. Aucun tableau de bord ni suivi analytique n'est inclus dans le MVP.

## 3. Les utilisateurs concernés

- **Emprunteur connecté** : enregistrer une annonce et retrouver sa liste personnelle.
- **Visiteur non connecté** : consulter les annonces, sans pouvoir créer ni consulter de favoris.

## 4. User stories et critères d'acceptation

### US-01 — Ajouter une annonce aux favoris

En tant qu'utilisateur connecté, je veux ajouter une annonce à mes favoris afin de la retrouver plus tard.

```text
AC-01.1  Given une annonce existante et un utilisateur connecté
         When  il ajoute cette annonce à ses favoris
         Then  le favori est créé et la réponse indique le succès de l'opération

AC-01.2  Given une annonce déjà présente dans mes favoris
         When  je tente de l'ajouter une seconde fois
         Then  la requête est refusée comme conflit et un seul favori demeure

AC-01.3  Given une annonce inexistante ou un utilisateur non connecté
         When  une tentative d'ajout est faite
         Then  elle est refusée avec le statut approprié (404 ou 401) et aucun favori n'est créé

AC-01.4  Given un utilisateur connecté
         When  il ajoute une annonce aux favoris
         Then  son identité provient du jeton et non d'un identifiant fourni par le client
```

### US-02 — Consulter sa liste de favoris

En tant qu'utilisateur connecté, je veux voir les annonces que j'ai enregistrées afin de les retrouver facilement.

```text
AC-02.1  Given un utilisateur connecté ayant des favoris
         When  il consulte sa liste
         Then  seules ses annonces favorites sont retournées, de la plus récemment enregistrée à la plus ancienne

AC-02.2  Given un utilisateur connecté sans favori
         When  il consulte sa liste
         Then  une liste vide est retournée

AC-02.3  Given un utilisateur non connecté
         When  il consulte la liste des favoris
         Then  l'accès est refusé avec le statut 401

AC-02.4  Given deux utilisateurs ayant chacun des favoris
         When  l'un consulte sa liste
         Then  il ne voit aucun favori appartenant à l'autre utilisateur
```

### US-03 — Retirer une annonce des favoris

En tant qu'utilisateur connecté, je veux retirer une annonce de mes favoris afin de garder ma liste à jour.

```text
AC-03.1  Given une annonce dans mes favoris
         When  je la retire
         Then  le favori est supprimé et l'annonce reste inchangée

AC-03.2  Given une annonce qui n'est pas dans mes favoris
         When  je tente de la retirer
         Then  la requête retourne 404 et aucun favori d'un autre utilisateur n'est modifié

AC-03.3  Given un utilisateur non connecté
         When  il tente de retirer un favori
         Then  l'accès est refusé avec le statut 401
```

## 5. Hors périmètre

- Partager publiquement sa liste ou consulter celle d'un autre utilisateur.
- Notifications, recommandations, alertes de disponibilité ou recherche dans les favoris.
- Pagination ou tri configurable de la liste.
- Suppression ou modification des annonces depuis la liste des favoris.
- Collecte d'événements analytiques ou tableau de bord de métriques.

## 6. Évaluation technique

### 6.1. Impacts par couche

| Couche | Impact |
|---|---|
| Base de données (tables, contraintes, migration) | Ajouter une table `favorites` liée à `users` et `items`, avec une contrainte unique sur `(user_id, item_id)`, des clés étrangères en cascade et une migration réversible. |
| Modèle métier (règles, où elles sont vérifiées) | Un utilisateur authentifié peut enregistrer une annonce existante une seule fois. La liste est filtrée par l'identité authentifiée; la suppression cible uniquement le couple utilisateur-annonce courant. |
| API (routes, codes de statut) | Ajouter `GET /favorites`, `POST /favorites/{item_id}` et `DELETE /favorites/{item_id}`. Réutiliser la représentation `ItemRead` pour les annonces retournées. |
| Autorisation (qui a le droit de quoi) | Les trois opérations exigent `CurrentUser`. Le serveur déduit toujours `user_id` du jeton; aucun identifiant utilisateur n'est accepté dans le corps ou les paramètres de l'API. |
| Frontend (écrans, formulaires) | Ajouter une page `/favorites`, des actions d'ajout/retrait sur les annonces et un état visuel indiquant si l'annonce est déjà enregistrée. Les actions ne sont proposées qu'aux utilisateurs connectés. |
| Prérequis absents de l'existant | Aucune table ni route de favoris n'existe. L'authentification, les annonces publiques, le client API du frontend et les couches router/service/repository sont déjà présents. |

### 6.2. Risques

- **Sécurité** : ne jamais accepter `user_id` fourni par le client; appliquer le filtre utilisateur dans le service/repository pour chaque opération.
- **Données existantes** : la table est nouvelle et vide; supprimer un compte ou une annonce doit supprimer ses favoris associés sans modifier l'annonce ni les autres utilisateurs.
- **Concurrence** : deux ajouts simultanés du même favori doivent rester uniques grâce à la contrainte en base; le conflit de cette contrainte est traduit en réponse métier `409`.
- **Performance** : charger la liste avec les données des annonces et du propriétaire en requête groupée, plutôt qu'une requête par favori.

### 6.3. Taille estimée

**M** — la fonctionnalité traverse le modèle et la migration, les règles d'autorisation, l'API et plusieurs écrans du frontend, mais ne modifie pas le cycle de réservation.

## 7. Options et compromis

| Question | Option A | Option B | Décision et raison |
|---|---|---|---|
| Identité propriétaire du favori | Déduite du jeton authentifié. | Envoyée par le client. | Option A : évite l'usurpation et respecte les conventions du projet. |
| Doublon lors de l'ajout | Répondre `409` et conserver l'entrée initiale. | Traiter l'ajout comme une opération idempotente. | Option A pour rendre le doublon visible et s'aligner sur les conflits métier existants; l'unicité reste garantie par la base. |
| Portée de la liste | L'utilisateur consulte uniquement sa propre liste. | Permettre de demander la liste d'un utilisateur par identifiant. | Option A : la route `GET /favorites` n'accepte aucun identifiant utilisateur. |
| Annonces indisponibles | Peuvent rester dans la liste tant qu'elles existent. | Les retirer ou les masquer automatiquement. | Option A : un favori sert à retrouver une annonce; son état de disponibilité reste affiché dans l'annonce. |
| Ajout de sa propre annonce | Autorisé à tout utilisateur connecté pour toute annonce existante. | Interdit au propriétaire de l'annonce. | Option A pour le MVP : le modèle ne distingue pas des rôles emprunteur/propriétaire au niveau du compte et aucune restriction produit n'est spécifiée. |
| Retrait d'un favori absent | Répondre `404`. | Répondre `204` de façon idempotente. | Option A afin de signaler que le favori demandé n'existe pas dans la liste de l'utilisateur courant. |

## 8. MVP et itérations suivantes

- **MVP** : ajouter un favori, consulter sa propre liste et retirer un favori; stockage unique par couple utilisateur-annonce; accès protégé par authentification; annonces affichées avec leur état courant; actions accessibles depuis la liste et le détail des annonces.
- **V2** : pagination ou filtres de la liste si son volume le justifie.
- **Plus tard / backlog** : alertes lorsqu'une annonce favorite redevient disponible, partage volontaire d'une liste et recommandations.

## 9. Questions ouvertes

- Faut-il éventuellement interdire aux propriétaires d'enregistrer leurs propres annonces ?
- Faut-il conserver les favoris d'une annonce lorsqu'elle devient indisponible ? Le MVP les conserve tant que l'annonce existe.
- La liste devra-t-elle être paginée si le nombre de favoris augmente ?
