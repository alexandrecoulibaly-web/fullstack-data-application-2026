from app.core.exceptions import EmailAlreadyUsed
from app.core.security import hash_password, verify_password
from app.models.user import User
from app.repositories.user import UserRepository
from app.schemas.user import UserCreate


class AuthService:
    def __init__(self, users: UserRepository) -> None:
        self.users = users

    def register(self, payload: UserCreate) -> User:
        if self.users.get_by_email(str(payload.email)) is not None:
            raise EmailAlreadyUsed("Cette adresse email est déjà utilisée")

        user = User(
            email=str(payload.email),
            password_hash=hash_password(payload.password),
            display_name=payload.display_name,
        )
        return self.users.add(user)

    def authenticate(self, email: str, password: str) -> User | None:
        user = self.users.get_by_email(email)
        if user is None or not verify_password(password, user.password_hash):
            return None
        return user
