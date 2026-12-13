# Sécurité — étapes 4 à 6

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
