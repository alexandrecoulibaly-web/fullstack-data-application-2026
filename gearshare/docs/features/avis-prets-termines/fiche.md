# Fiche feature — Avis sur les prêts terminés

**Statut** : validee
**Auteurs** :
**Date** : 2026-12-16

## 1. Le problème

Les personnes qui consultent une annonce ne disposent pas d’un retour d’expérience sur les prêts déjà réalisés. Elles ont donc peu d’éléments pour apprécier la qualité de l’expérience associée au matériel.

**Signal observé** : l’application ne permet actuellement ni de recueillir ni de consulter des avis.

## 2. L’hypothèse et la métrique

> Si les emprunteurs peuvent évaluer un prêt après sa clôture et que les visiteurs peuvent consulter les avis sur l’annonce, alors les prêts terminés fourniront un signal d’expérience consultable.

- **Métrique** : part des prêts terminés donnant lieu à un avis, suivie par période de clôture, ainsi que délai entre clôture et dépôt. Aucune cible chiffrée n’est définie pour le MVP.

## 3. Les utilisateurs concernés

- **Emprunteur** : évaluer son expérience après la clôture explicite du prêt par le prêteur.
- **Prêteur / propriétaire du matériel** : clôturer une réservation active et partager un historique d’expérience sur son annonce.
- **Visiteur d’une annonce** : consulter la moyenne, le nombre d’avis et les avis individuels, commentaires compris.

## 4. User stories et critères d’acceptation

### US-01 — Clôturer un prêt

En tant que prêteur, je veux clôturer explicitement une réservation active afin de confirmer que le prêt est terminé.

```text
AC-01.1  Given une réservation active dont je possède le matériel
         When  je confirme la clôture
         Then  la réservation devient terminée et l’emprunteur peut déposer un avis

AC-01.2  Given une réservation active appartenant à un autre propriétaire
         When  je tente de la clôturer
         Then  la clôture est refusée et la réservation reste active

AC-01.3  Given une réservation inexistante ou qui n’est plus active
         When  je tente de la clôturer
         Then  la clôture est refusée

AC-01.4  Given une personne non connectée
         When  elle tente de clôturer une réservation
         Then  la clôture est refusée
```

### US-02 — Déposer un avis

En tant qu’emprunteur, je veux noter un prêt terminé et ajouter un commentaire facultatif afin de partager mon expérience.

```text
AC-02.1  Given une réservation terminée dont je suis l’emprunteur et sans avis
         When  je soumets une note entière de 1 à 5 avec ou sans commentaire
         Then  mon avis est enregistré et ne peut pas être modifié

AC-02.2  Given une réservation active ou annulée
         When  son emprunteur tente de déposer un avis
         Then  l’avis est refusé

AC-02.3  Given une réservation terminée dont je ne suis pas l’emprunteur
         When  je tente de déposer un avis
         Then  l’avis est refusé

AC-02.4  Given une réservation qui possède déjà un avis
         When  son emprunteur tente d’en déposer un autre
         Then  le doublon est refusé et l’avis initial reste inchangé

AC-02.5  Given une note non entière ou hors de l’intervalle de 1 à 5
         When  je soumets un avis
         Then  l’avis est refusé

AC-02.6  Given une réservation inexistante ou une personne non connectée
         When  un avis est soumis
         Then  l’avis est refusé
```

### US-03 — Consulter les avis d’une annonce

En tant que visiteur, je veux consulter la note moyenne, le nombre d’avis et les avis individuels afin de prendre ma décision avec davantage de contexte.

```text
AC-03.1  Given une annonce avec un ou plusieurs avis
         When  je consulte l’annonce
         Then  la moyenne et le nombre d’avis sont affichés, ainsi que les notes et commentaires individuels

AC-03.2  Given une annonce sans avis
         When  je consulte l’annonce
         Then  aucun avis ni moyenne fictive n’est affiché et l’absence d’avis est indiquée

AC-03.3  Given une annonce inexistante
         When  je tente de consulter ses avis
         Then  la consultation est refusée et l’absence de l’annonce est indiquée
```

## 5. Hors périmètre

- Modifier un avis après son dépôt.
- Clôturer automatiquement un prêt à la date de fin : la clôture est une action explicite du propriétaire.
- Les réponses des propriétaires aux avis ne sont pas incluses dans le MVP.

## 6. Évaluation technique

### 6.1. Impacts par couche

| Couche | Impact |
|---|---|
| Base de données (tables, contraintes, migration) | Ajouter le stockage des avis, lié chacun à une réservation. Garantir l’unicité par réservation et une note entière comprise entre 1 et 5; permettre un commentaire absent. Ajouter une migration réversible. |
| Modèle métier (règles, où elles sont vérifiées) | Ajouter la clôture explicite d’une réservation active. Vérifier le propriétaire pour la clôture, l’emprunteur et le statut terminé pour l’avis, ainsi que l’absence de doublon. Mettre à jour la moyenne et le nombre persistés dans l’annonce à chaque dépôt d’avis. |
| API (routes, codes de statut) | Ajouter les opérations de clôture, dépôt et consultation d’avis; inclure les données d’avis et l’agrégat dans la lecture de l’annonce. |
| Autorisation (qui a le droit de quoi) | Clôture réservée au propriétaire du matériel; dépôt réservé à l’emprunteur de la réservation terminée; lecture des avis individuels selon la visibilité publique de l’annonce. |
| Frontend (écrans, formulaires) | Ajouter l’action de clôture dans les réservations, le formulaire d’avis pour l’emprunteur et l’affichage de la moyenne, du nombre et des avis individuels sur l’annonce. |
| Prérequis absents de l’existant | Le statut `terminee` est déjà admis, mais aucune action ne clôture une réservation. Le stockage, les règles, les opérations et l’affichage des avis ainsi que l’agrégat sur les annonces sont absents. |

### 6.2. Risques

- **Sécurité** : vérifier les droits à chaque opération à partir de l’identité authentifiée; ne pas se fier à un identifiant d’emprunteur ou de propriétaire fourni par le client.
- **Données existantes** : la migration laisse les réservations existantes inchangées. Celles déjà terminées restent évaluables; sans `closed_at`, elles ne sont pas incluses dans les mesures historiques par période.
- **Performance** : l’agrégat persistant doit être mis à jour dans la même transaction que l’avis. Charger les avis individuels de façon groupée pour ne pas multiplier les requêtes.

### 6.3. Taille estimée

**M** — le périmètre traverse la base de données, les règles métier, l’API et l’interface, avec plusieurs vérifications d’autorisation et d’unicité. Le cycle de réservation existe déjà, mais la clôture explicite reste à ajouter.

## 7. Options et compromis

| Question | Option A | Option B | Décision et raison |
|---|---|---|---|
| Déclenchement de fin du prêt | Clôture explicite par le propriétaire; correspond au contrôle demandé, mais demande une action. | Clôture automatique à la date de fin; réduit les actions, mais ne confirme pas que le prêt a réellement été rendu. | Option A pour plus de clarté niveau utilisateur quant à l'annulation de l'emprunt. |
| Un avis par réservation | Avis unique et immuable; limite les doublons et les changements après coup. | Avis modifiable pendant une période; permet les corrections, mais complexifie la règle et son suivi. | Option A pour éviter les modifications soudaines et mal intentionnées pour un produit.  |
| Calcul de la moyenne et du nombre | Calcul à la lecture; reflète directement les avis présents. | Agrégat stocké; peut accélérer les lectures, mais doit rester cohérent avec les avis. | Option B pour éviter de synchroniser le calcul à la page et biaiser le visiteur. |
| Contenu visible sur l’annonce | Afficher moyenne, nombre, notes et commentaires; donne le contexte des évaluations. | Afficher uniquement moyenne et nombre; limite l’exposition des commentaires. | Option A pour garder le plus de transparence pour le visteur. |

## 8. MVP et itérations suivantes

- **MVP** : clôture explicite d’une réservation active par son propriétaire; dépôt par l’emprunteur d’un avis unique et immuable (note entière de 1 à 5, commentaire facultatif); affichage des avis individuels, de la moyenne et du nombre sur l’annonce. Stories incluses : US-01, US-02 et US-03.
- **V2** : à définir selon les retours et la mesure de la part de prêts terminés évalués.
- **Plus tard / backlog** : réponses des propriétaires aux avis.

## 9. Questions ouvertes

- Quelle longueur maximale autoriser pour le commentaire ?
- Quelle précision et quel arrondi utiliser pour la moyenne affichée ?
- Quel nom ou niveau d’anonymisation afficher avec un avis ?
- La suppression d’un avis par son auteur ou par modération doit-elle être possible, malgré son caractère non modifiable ?
