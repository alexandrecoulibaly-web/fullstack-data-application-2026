---
name: fiche-feature
description: Rédige la fiche d'une nouvelle fonctionnalité de GearShare dans docs/features/<nom>/fiche.md. À utiliser quand on demande de cadrer, spécifier, décrire ou rédiger la PRD d'une feature, avant tout plan ou tout code.
---

# Rédiger une fiche feature

1. Ne rédige rien tout de suite. Pose les questions une série à la fois sur le problème,
   les utilisateurs, les cas de refus, le périmètre hors MVP et les critères mesurables.
2. Lis le code concerné : modèles, migrations, services, repositories, routers, schémas,
   tests et frontend. Signale explicitement tout prérequis absent de l'existant.
3. Remplis `docs/templates/fiche-feature.md` et écris le résultat dans
   `docs/features/<nom>/fiche.md`, où `<nom>` est court et en minuscules.
4. Formule le problème sans solution. Une hypothèse doit être vérifiable et comporter une métrique.
5. Écris au moins trois user stories pertinentes, quand elles existent, avec des critères Given /
   When / Then observables de l'extérieur.
6. Chaque user story contient au moins un critère de refus : non connecté, mauvais rôle ou
   propriétaire, ressource absente, doublon ou donnée invalide selon le cas.
7. Les critères d'acceptation ne mentionnent ni route HTTP, ni code HTTP, ni classe Python,
   ni table SQL : ils décrivent uniquement le comportement attendu.
8. Dans « Options et compromis », propose les options structurantes avec leurs raisons,
   mais laisse la colonne « Décision » vide.
