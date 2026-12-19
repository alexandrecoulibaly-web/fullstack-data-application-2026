# Fiche feature — Acceptation des réservations et identification des profils

**Statut** : validée
**Auteurs** :
**Date** : 2026-12-19

## 1. Le problème

Une réservation est actuellement confirmée dès sa création. Le propriétaire du matériel ne peut
donc pas examiner une demande avant de s'engager, ni refuser une demande. De plus, l'interface
n'identifie pas visuellement les utilisateurs dans les parcours de connexion et de réservation,
ce qui rend moins évident de savoir qui demande ou gère un prêt.

**Signal observé** : le service crée les réservations avec le statut `active`, et le parcours
actuel ne propose aucune action d'acceptation ou de refus. Les comptes ont un nom d'affichage,
mais aucun repère de profil n'est montré dans l'interface.

## 2. L'hypothèse et la métrique

> Si les demandes commencent en attente, que le propriétaire peut les accepter ou les refuser,
> et que les utilisateurs sont reconnaissables par un repère de profil, alors les propriétaires
> garderont le contrôle de leurs disponibilités et les échanges autour des réservations seront
> plus clairs.

- **Métrique** : nombre et proportion de demandes acceptées, refusées et encore en attente, ainsi
  que le délai entre la demande et la décision. Pour l'identification, vérifier en recette que le
  profil de l'utilisateur connecté et l'identité de la personne qui réserve sont visibles aux
  personnes autorisées. Aucune cible chiffrée n'est définie pour le MVP.

## 3. Les utilisateurs concernés

- **Emprunteur** : envoyer une demande, suivre son état et reconnaître le compte utilisé.
- **Propriétaire du matériel** : identifier l'emprunteur, accepter une demande compatible avec les
  réservations confirmées ou la refuser.
- **Utilisateur connecté** : reconnaître son propre profil dans l'interface.

## 4. User stories et critères d'acceptation

### US-01 — Créer une demande de réservation

En tant qu'emprunteur, je veux envoyer une demande qui reste en attente afin que le propriétaire
puisse décider avant que la réservation soit confirmée.

```text
AC-01.1  Given un utilisateur connecté et une demande valide sans chevauchement avec une réservation confirmée
         When  il soumet la demande
         Then  la réservation est créée avec le statut en_attente et l'emprunteur vient de son identité authentifiée

AC-01.2  Given une personne non connectée, un objet absent ou des dates invalides
         When  elle soumet une demande
         Then  la demande est refusée et aucune réservation n'est créée

AC-01.3  Given une demande dont les dates chevauchent une réservation déjà confirmée
         When  l'emprunteur la soumet
         Then  la demande est refusée et la réservation confirmée reste inchangée

AC-01.4  Given une autre demande en attente sur tout ou partie des mêmes dates
         When  un emprunteur soumet une demande valide
         Then  la demande peut être créée en attente sans confirmer ni bloquer l'autre demande
```

### US-02 — Décider d'une demande

En tant que propriétaire, je veux accepter ou refuser une demande en attente afin de maîtriser les
réservations de mon matériel.

```text
AC-02.1  Given une demande en attente pour mon matériel et aucune réservation confirmée chevauchante
         When  je l'accepte
         Then  son statut devient confirmé (active)

AC-02.2  Given une demande en attente et une réservation confirmée qui chevauche ses dates
         When  je tente de l'accepter
         Then  l'acceptation est refusée comme conflit et la demande reste en attente

AC-02.3  Given plusieurs demandes en attente qui se chevauchent
         When  des décisions d'acceptation concurrentes sont prises
         Then  au plus une demande devient confirmée pour les dates qui se chevauchent

AC-02.4  Given une demande en attente pour mon matériel
         When  je la refuse
         Then  son statut devient refusée et elle ne bloque aucune date

AC-02.5  Given une demande qui ne concerne pas mon matériel ou une personne non connectée
         When  une action d'acceptation ou de refus est tentée
         Then  l'action est refusée et le statut de la demande ne change pas

AC-02.6  Given une réservation absente ou déjà décidée, annulée ou terminée
         When  une nouvelle décision est tentée
         Then  l'action renvoie une erreur explicite et ne modifie pas la réservation
```

### US-03 — Identifier les utilisateurs

En tant qu'utilisateur, je veux voir une icône de profil et un nom d'affichage afin de reconnaître
le compte connecté et la personne liée à une réservation.

```text
AC-03.1  Given un utilisateur authentifié
         When  il consulte les pages de l'application
         Then  son icône de profil et son nom d'affichage sont visibles dans la navigation

AC-03.2  Given un propriétaire ou un emprunteur autorisé à voir une réservation
         When  il consulte cette réservation
         Then  le profil de l'emprunteur est identifiable par son icône et son nom d'affichage

AC-03.3  Given un utilisateur qui n'est pas autorisé à voir une réservation
         When  il consulte les réservations d'un objet
         Then  aucune identité ni donnée de réservation privée ne lui est révélée

AC-03.4  Given une page affichant un profil
         When  son identité est présentée
         Then  l'adresse courriel et les autres données privées ne sont pas affichées
```

## 5. Hors périmètre

- Téléverser une photo, modifier une image de profil ou gérer une galerie d'avatars.
- Notifications par courriel ou notification push lors d'une demande ou d'une décision.
- Contre-proposition de dates, négociation ou modification d'une demande après son envoi.
- Annulation d'une réservation confirmée par le propriétaire dans le cadre de cette feature.
- Historique analytique ou tableau de bord des taux de conversion.

## 6. Évaluation technique

### 6.1. Impacts par couche

| Couche | Impact |
|---|---|
| Base de données (tables, contraintes, migration) | Étendre la contrainte de statut des réservations pour les états `en_attente` et `refusee`. Préserver les réservations `active` existantes comme confirmées. Migration réversible avec traitement explicite des nouvelles valeurs au retour arrière. |
| Modèle métier (règles, où elles sont vérifiées) | Créer en attente; accepter seulement une demande en attente après nouvelle vérification des chevauchements avec les réservations confirmées; refuser seulement une demande en attente. Sérialiser les acceptations concurrentes d'un même objet. |
| API (routes, codes de statut) | Ajouter des actions d'acceptation et de refus; inclure l'état et le nom public nécessaire à l'affichage. `201` pour la demande, `200` pour une décision, `401` sans authentification, `403` sans droit, `404` si absent, `409` si conflit d'état ou de dates, `422` pour une donnée invalide. |
| Autorisation (qui a le droit de quoi) | Seul le propriétaire de l'objet peut accepter ou refuser. L'emprunteur est toujours déduit du jeton. Restreindre la lecture des demandes et des identités au propriétaire et à l'emprunteur concerné. |
| Frontend (écrans, formulaires) | Afficher les statuts en français, les actions au propriétaire et l'état de sa demande à l'emprunteur. Montrer l'icône et le nom dans la navigation et les réservations visibles par l'utilisateur. |
| Prérequis absents de l'existant | Les comptes disposent déjà d'un `display_name`, mais pas d'icône. Une icône générée à partir du nom peut être rendue sans nouveau champ ni stockage d'image. Les transitions attente/acceptation/refus et les restrictions de visibilité restent à ajouter. |

### 6.2. Risques

- **Sécurité** : dériver l'emprunteur du jeton; vérifier côté serveur la propriété de l'objet et les droits de lecture; ne pas exposer courriel, identifiants internes ou demandes d'autres emprunteurs.
- **Données existantes** : conserver les réservations `active` comme confirmées après migration. Les nouvelles réservations seulement commencent en attente.
- **Cohérence** : deux propriétaires ne peuvent pas accepter simultanément des demandes qui se chevauchent. La vérification d'acceptation doit être atomique ou sérialisée par objet, et pas seulement faite dans l'interface.
- **Performance** : charger les profils avec les réservations en lots pour éviter une requête par réservation.

### 6.3. Taille estimée

**M** — la feature modifie le cycle de réservation et sa migration, ajoute des contrôles
d'autorisation et un contrôle de chevauchement concurrent, puis touche plusieurs vues frontend.
L'icône générée depuis le nom reste légère et ne demande pas de stockage de fichiers.

## 7. Options et compromis

La colonne « Décision » est à compléter avant validation de la fiche.

| Question | Option A | Option B | Décision et raison |
|---|---|---|---|
| Icône de profil | Initiales du nom affiché, générées sans stockage d'image. | Image téléversée par l'utilisateur, avec stockage et modération. | Option A car je veux juste avoir l'initial du nom. |
| Demandes en attente chevauchantes | Autoriser plusieurs demandes et appliquer la règle « premier accepté, premier confirmé ». | Bloquer la création d'une demande si un autre créneau en attente chevauche. | Option A afin que le prêteur puisse choisir de lui-même.|
| Visibilité de l'identité | Nom et icône visibles uniquement au propriétaire et à l'emprunteur concernés. | Nom et icône visibles à tout utilisateur connecté qui consulte l'objet. | Option A pour rester confidentiel. |
| Valeur de statut confirmée | Conserver `active` en base et le présenter comme « confirmée » dans l'interface. | Renommer le statut existant en `confirmee` avec migration de données. | Option A pour conserver en base et afficher dans l'interface. |

## 8. MVP et itérations suivantes

- **MVP** : création en attente, acceptation/refus par le propriétaire, contrôle des chevauchements
  confirmés à la décision, visibilité des demandes limitée aux personnes concernées, repère de
  profil sans photo téléversée. Stories incluses : US-01, US-02 et US-03.
- **V2** : choix définitif du style d'icône et éventuelle personnalisation légère; notifications
  de décision si les retours le justifient.
- **Plus tard / backlog** : images de profil téléversées, gestion et modération des images,
  contre-propositions et statistiques détaillées.

## 9. Questions ouvertes

- Valider l'icône générée par initiales pour le MVP ou exiger une image personnalisable.
- Confirmer que plusieurs demandes en attente peuvent se chevaucher et que seule l'acceptation
  engage la disponibilité.
- Confirmer le niveau de visibilité du nom et de l'icône des emprunteurs.
- Une demande refusée peut-elle être soumise à nouveau pour les mêmes dates, ou faut-il conserver
  et afficher l'historique des décisions ?
- Quels libellés français utiliser pour chaque état dans l'interface et l'API ?
