# Dossier de review et traces de prompts — GearShare

Ce document rassemble les preuves de la démarche de développement avec un agent : cadrage,
instructions, prompts, itérations, revues, vérifications et recul critique. Il complète les
spécifications et plans des fonctionnalités ; il ne remplace ni les diffs Git ni les revues de PR.

## 1. Index des preuves du projet

| Élément évalué | Preuve dans le dépôt |
|---|---|
| Spécifications | [Fiche avis](../docs/features/avis-prets-termines/fiche.md), [fiche favoris](../docs/features/favoris/fiche.md), [fiche demandes de réservation](../docs/features/accref/fiche.md) |
| Instructions projet | [AGENTS.md](../AGENTS.md) |
| Instructions spécialisées | [Agent planificateur](../.github/agents/planificateur.agent.md), [agent relecteur](../.github/agents/relecteur.agent.md), [skill fiche-feature](../.github/skills/fiche-feature/SKILL.md) |
| Plans d'implémentation | [Avis](../docs/features/avis/plan.md), [favoris](../docs/features/favoris/plan.md), [demandes de réservation](../docs/features/accref/plan.md) |
| Reviews techniques | [Couches](../docs/review-couches.md), [migrations](../docs/review-migrations.md), [sécurité](../docs/security.md), [cas de chevauchement](../docs/cas-tests-chevauchement.md), [choix de migration](../docs/choix-migrations.md) |
| Livraison et échanges d'équipe | Historique Git local; PR d'acceptation/refus visible dans l'historique du dépôt |
| Résultats de tests | Commandes et résultats consignés dans les plans/reviews et ci-dessous |

## 2. Comment consigner une itération

### Fiche d'itération

#### [Feature] — étape [X] — [date]

- **Spécification / plan :** lien vers la fiche et l'étape exacte.
- **Objectif et périmètre :** ce qui devait changer et les fichiers explicitement autorisés.
- **Agent / modèle / mode :** noter les informations visibles dans l'outil; sinon « non retrouvé ».
- **Prompt exact :**

  ```text
  Très bien ! La première feature que je veux implémenter est : 1. **Favoris **
    Un emprunteur connecté pourrait enregistrer une annonce et retrouver ses favoris dans une liste dédiée. Prévoir un seul favori par personne et par annonce, et empêcher l’accès à la liste d’un autre utilisateur. Crée moi la fiche-feature adaptée pour cette nouvelle fonctionnalité en t'aident du template Crée également le plan nécessaire que tu mets dans docs/features/favoris/plan.md avec le template [plan-implementation.md](file:///c%3A/Users/amkco/fullstack-data-application-2026/gearshare/docs/templates/plan-implementation.md)
  ```

## 3. Extraits de prompts déjà conservés

Les éléments ci-dessous proviennent de l'ancienne version de ce document. Ils sont incomplets :
aucune date, réponse de l'agent, itération, résultat de test ou référence de commit n'y était
associé. Ils ne constituent donc pas, à eux seuls, une trace complète.

### Feature avis sur les prêts terminés

Extrait conservé : « Élabore la fiche de la fonctionnalité des avis sur les prêts terminés. »
Le document source mentionne aussi le skill `SKILL.md`; confirmer dans l'historique quel skill et
quel prompt exact ont été utilisés.

### Feature demandes de réservation et profil

L'ancienne note contient le prompt de création de fiche et de plan pour la deuxième feature,
ainsi que des consignes d'implémentation par étape. Reporter les prompts complets depuis
l'historique de conversation ou des sessions de l'agent, puis associer chacun à son commit/PR et
aux corrections de review. La note d'origine s'interrompt au milieu d'une liste de problèmes :
ne pas présenter cette liste tronquée comme une trace terminée.


| Fonctionnalité | Fiche / plan | Prompts et itérations récupérés ? |
|---|---|---|
| Avis sur les prêts terminés | [Fiche](../docs/features/avis-prets-termines/fiche.md) / [plan](../docs/features/avis/plan.md) | Effectue seulement l'étape x du plan. Citez explicitement le plan et indiquez que les modifications doivent rester limitées aux fichiers de cette étape : modifie le code ; ajoute les tests ; lance les tests jusqu’à obtenir un résultat vert. Relis le diff pour que : aucun fichier hors périmètre ; aucune règle de métier placée dans un router ; les autorisations sont correctement appliquées ; les contraintes restent cohérentes. |
| Favoris | [Fiche](../docs/features/favoris/fiche.md) / [plan](../docs/features/favoris/plan.md) | Même prompt |
| Acceptation/refus et profils | [Fiche](../docs/features/accref/fiche.md) / [plan](../docs/features/accref/plan.md) | Même prompt |

## 4. État de la vérification à cette revue

Résultats exécutés dans Docker le 20 décembre 2026 :

| Périmètre | Commande depuis `gearshare/` | Résultat |
|---|---|---|
| Backend | `docker compose run --rm --no-deps backend pytest -q` | **121 tests passés**; deux avertissements de dépendances, sans échec. |
| Frontend | `docker compose run --rm --no-deps -v .\frontend\tests:/code/tests frontend python -m unittest discover -s tests -v` | Avant correction, **28 tests passés, 2 échoués** : l'initiale de profil avait été remplacée par du texte fixe. Après correction, **30 tests passés**. |
| Démarrage complet / recette navigateur | Non exécutés dans cette revue | À faire sur un clone propre avec `.env` local, migration initiale, parcours à deux comptes et contrôles d'accès. |

Ne pas assimiler des tests frontend avec API simulée à une recette intégrée : ils vérifient le
contrat et le rendu, pas l'échange réel avec PostgreSQL et le backend démarré.

## 5. Avis sur l'agent Chat

L'agent IA s'est montré très performant pour respecter les règles définies dans le plan initial, avec un taux de réussite d'environ 99 %. Quelques écarts ont toutefois nécessité une intervention manuelle de ma part :

==> Périmètre des tests (backend / frontend) : les tests sont requis des deux côtés, mais la vérification grep -rn "test_ac_" backend/tests ne couvre que le backend. J'ai donc dû ajuster/compléter ce point.

Côté backend : 

- `grep -rn "test_ac_" backend/tests` retrouve un test pour chaque ligne du tableau de traçabilité du backend.
- `docker compose run --rm backend pytest` passe intégralement pour le backend.

Côté frontend : 

- `grep -rn "test_ac_" frontend/tests` retrouve un test pour chaque ligne du tableau de traçabilité du frontend.
- `docker compose run --rm -v .\frontend\tests:/code/tests frontend python -m unittest discover -s tests -v` passe intégralement pour le frontend.

==> Fichier hors plan : un fichier supplémentaire n'était pas prévu dans le plan initial et a dû être modifié pour résoudre un problème rencontré en cours d'exécution.