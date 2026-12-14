# Sécurité et authentification — étapes 4 à 9

## État

Les étapes 4 à 6 du TP d'authentification sont implémentées côté backend :

- `get_current_user` valide le Bearer JWT, recharge le compte avec le repository et renvoie le
  même `401` avec `WWW-Authenticate: Bearer` si le jeton manque, est invalide/expiré ou si le
  compte n'existe plus ;
- `GET /auth/me` renvoie le compte authentifié ;
- la création d'items et de réservations prend respectivement le propriétaire et l'emprunteur dans
  l'identité authentifiée, jamais dans les données métier envoyées par le client ;
- les routes de modification/suppression d'items et toutes les routes de réservation exigent une
  authentification ;
- seuls le propriétaire d'un item peut le modifier ou le supprimer. Une réservation peut être
  annulée par son emprunteur ou par le propriétaire de l'item ;
- les tests d'autorisation couvrent les jetons invalides, l'usurpation d'identifiant, les refus
  `403` et les personnes autorisées à annuler.

Les lectures `GET /items` et `GET /items/{id}` restent publiques conformément à la matrice du TP.
Les autres routes de réservation sont accessibles à tout utilisateur authentifié, comme demandé
par cette matrice ; elles ne sont pas filtrées par utilisateur.

## Étape 7 — Authentification côté frontend

Le frontend fournit maintenant l'inscription, la connexion et la déconnexion. Il conserve le JWT
dans un cookie `HttpOnly`, `SameSite=Lax`, dont la durée correspond à `expires_in`; `Secure` est
activé par défaut et désactivé explicitement dans Compose pour le développement local en HTTP.
Les formulaires de connexion et d'inscription ne réaffichent jamais le mot de passe.

Le jeton est lu du cookie par une dépendance et fourni comme argument à chaque appel API protégé.
Il n'est jamais stocké dans l'instance partagée de `ApiClient`. Le frontend ne valide pas le JWT :
un `401` du backend efface le cookie et redirige vers la connexion. La déconnexion est exclusivement
un `POST`.

Le paramètre `suivant` n'accepte qu'un chemin local du site; une destination externe ou une URL
relative au réseau comme `//example.com` retombe sur `/items`. Les pages publiques d'items restent
consultables sans cookie; une réservation anonyme est redirigée vers la connexion.
Les tests vérifient ces flux avec le client HTTP de FastAPI; la validation manuelle dans deux
navigateurs et avec une base de données réelle reste à faire.

## Étape 8 — Réponses aux questions de sécurité

- **Secret JWT faible :** un JWT est signé, pas chiffré. Si la clé de signature est faible ou
  divulguée, un tiers peut fabriquer des jetons que le backend acceptera et se faire passer pour
  l'identifiant (`sub`) qu'ils contiennent. Si la vraie clé est publiée dans Git, il faut la
  remplacer immédiatement; supprimer le fichier ne retire pas les copies de l'historique ou des
  clones existants. La configuration refuse maintenant les secrets de moins de 32 octets et le
  texte fictif de `.env.example`. La longueur minimale ne prouve toutefois pas l'aléa : générer la
  valeur réelle avec un générateur cryptographique et la garder hors du dépôt, par exemple avec
  `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
- **Jeton expiré :** PyJWT vérifie `exp` au décodage. Le backend répond `401`; le frontend retire
  le cookie et renvoie à la connexion. Le test d'autorisation couvre l'expiration.
- **Compte supprimé :** `get_current_user` recherche le compte en base pour chaque requête. Si le
  compte n'existe plus, il répond avec le même `401` que pour un jeton invalide. Ce cas est testé.

Les manipulations manuelles qui affaiblissent volontairement le secret ou suppriment un compte ne
sont pas exécutées ici; leurs conséquences sont expliquées et les comportements défensifs sont
vérifiés par les tests.

## Étape 9 — Relecture finale

| Contrôle | Résultat et vérification |
|---|---|
| Secret hors du code, au moins 32 octets | OK : backend configuré par environnement; valeur active mesurée à 64 caractères hexadécimaux, soit 32 octets représentés; valeur d'exemple inactive. La provenance cryptographique ne peut pas être prouvée par inspection seule. |
| `.env` absent du dépôt et de l'historique | OK : ignoré par `gearshare/.gitignore`, non suivi, aucune entrée trouvée dans `git log --all -- gearshare/.env`. |
| Aucun `JWT_SECRET` au frontend | OK : configuration Compose du frontend limitée à `API_BASE_URL` et `COOKIE_SECURE`; vérifié dans la configuration rendue. |
| PBKDF2-HMAC-SHA256, 600 000 itérations, sel `secrets` et comparaison constante | OK : code et tests de hachage vérifiés. |
| `password_hash` absent des schémas de lecture | OK : aucune occurrence dans `backend/app/schemas`. |
| JWT restreint à `sub`, `iat`, `exp`; `exp` vérifié et algorithme explicite | OK : vérifié dans l'implémentation et les tests JWT. |
| Utilisateur rechargé en base et réponses `401` uniformes avec `WWW-Authenticate` | OK : couverture des jetons absents, invalides, expirés et des comptes supprimés. |
| Routes protégées, identité issue du JWT et propriété contrôlée dans les services | OK : tests anonymes de chaque route protégée, contrôles `403` pour un autre utilisateur et tests des rôles autorisés. Les lectures d'items demeurent publiques selon la matrice. Inscription et connexion restent publiques par conception. |
| Même réponse de login pour email inconnu et mauvais mot de passe | OK : tests vérifient le même statut et le même corps. |
| Longueur minimale et maximale du mot de passe | OK : tests aux limites du schéma (12 à 128 caractères). |
| Aucun mot de passe dans les logs applicatifs | OK : aucune instruction de journalisation applicative trouvée; les valeurs du formulaire ne sont pas incluses dans les messages d'erreur. |
| Jeton passé par appel API, cookie sûr et redirections locales | OK : tests du client API par utilisateur, du cookie, de `401`, du logout POST et de `suivant`. Aucun état de jeton n'est conservé dans `ApiClient`. |
| Aucune mutation via GET | OK : les routes mutantes frontend sont POST/PATCH; `/deconnexion` répond `405` à GET dans les tests. |

Les appels existants de hachage ne consignent pas les mots de passe. Les correspondances de la
recherche de secrets concernent les noms de variables/champs, les tests et la valeur fictive du
fichier d'exemple, pas la valeur privée de `.env`. Elle trouve aussi le mot de passe de démonstration
`gearshare` dans `seances/seance-3-database/tp/tp-db/docker-compose.yml` : c'est un exemple de cours,
pas un secret GearShare à réutiliser.

La suite backend complète a passé **53 tests** avec la commande ci-dessous; les **9 tests frontend**
ont également passé. Les tests backend d'authentification utilisent des repositories simulés : ils
valident les règles et contrats HTTP, mais ne constituent pas une preuve d'inscription/login
persistés contre la base réelle. La validation visuelle dans un navigateur et le scénario Alice/Bob
avec deux sessions restent des vérifications manuelles avant remise.

## Pourquoi `401` et `403` sont différents

- `401 Unauthorized` indique que l'identité n'a pas pu être établie : jeton absent ou invalide,
  jeton expiré, ou compte supprimé. La réponse inclut `WWW-Authenticate: Bearer` afin que le client
  sache quel mécanisme d'authentification est attendu.
- `403 Forbidden` indique que l'utilisateur est bien identifié, mais n'a pas le droit d'effectuer
  l'action sur cette ressource. L'identifiant de la ressource reste vérifié en base avant le contrôle
  de propriété ; une ressource inexistante produit donc `404`.

## Pourquoi ne pas accepter `owner_id` ou `borrower_id` du client ?

Un identifiant envoyé dans le corps d'une requête est contrôlé par l'appelant. Le client pourrait
donc choisir un autre compte. Ces champs ne font pas partie des schémas de création. Le backend
construit l'item ou la réservation avec l'identifiant du compte retourné par `get_current_user`.
Ainsi, même si une requête contient un `owner_id` ou un `borrower_id` supplémentaire, il ne détermine
pas l'identité enregistrée.

## Vérification

Les tests ciblés peuvent être lancés dans le conteneur backend, sans démarrer PostgreSQL :

```bash
docker compose run --rm --no-deps backend python -m pytest tests/test_security.py tests/test_auth.py tests/test_authorization.py -v
```

Les tests d'autorisation utilisent des repositories simulés pour isoler les règles d'accès ; les
tests existants de sécurité et d'authentification vérifient le hachage, le JWT, l'inscription et la
connexion.

La suite backend complète, comme dans la consigne de remise :

```bash
docker compose run --rm backend pytest -v
```

Les tests frontend se lancent avec :

```bash
docker compose run --rm --no-deps -v ./frontend/tests:/code/tests frontend python -m unittest discover -s /code/tests -v
```
