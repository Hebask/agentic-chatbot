from datetime import datetime, timedelta, timezone
from functools import lru_cache
from secrets import token_urlsafe

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from pwdlib.hashers.bcrypt import BcryptHasher
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import UnauthorizedError, ValidationError
from app.db.models import User
from app.schemas.auth import UserLoginRequest, UserRegisterRequest

_password_hash = PasswordHash.recommended()
_legacy_bcrypt = BcryptHasher()
_issuer = "agentic-chatbot"


@lru_cache
def _dummy_hash() -> str:
    return _password_hash.hash(token_urlsafe(32))


class AuthService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    def create_access_token(self, user: User) -> str:
        now = datetime.now(timezone.utc)
        return jwt.encode(
            {
                "sub": str(user.id),
                "iss": _issuer,
                "iat": now,
                "exp": now + timedelta(minutes=self.settings.jwt_access_token_expire_minutes),
            },
            self.settings.jwt_secret_key,
            algorithm=self.settings.jwt_algorithm,
        )

    def decode_access_token(self, token: str) -> int:
        error = UnauthorizedError("Invalid or expired bearer token")
        if len(token) > 4096:
            raise error
        try:
            payload = jwt.decode(
                token,
                self.settings.jwt_secret_key,
                algorithms=[self.settings.jwt_algorithm],
                issuer=_issuer,
                options={"require": ["sub", "iss", "iat", "exp"]},
            )
            subject = payload["sub"]
            if (
                not isinstance(subject, str)
                or not subject.isascii()
                or not subject.isdecimal()
                or len(subject) > 19
            ):
                raise error
            user_id = int(subject)
            if not 0 < user_id <= 2**63 - 1:
                raise error
        except jwt.InvalidTokenError:
            raise error from None
        return user_id

    def get_user_by_email(self, email: str) -> User | None:
        return self.db.scalar(select(User).where(User.email == email.strip().lower()))

    def get_user_by_id(self, user_id: int) -> User:
        user = self.db.get(User, user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError("Invalid or expired bearer token")
        return user

    def register_user(self, payload: UserRegisterRequest) -> User:
        existing_user = self.get_user_by_email(payload.email)
        if existing_user is not None:
            raise ValidationError("A user with this email already exists")

        user = User(
            email=payload.email.lower(),
            full_name=payload.full_name,
            hashed_password=_password_hash.hash(payload.password.get_secret_value()),
            is_active=True,
        )
        self.db.add(user)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            if self.get_user_by_email(payload.email) is not None:
                raise ValidationError("A user with this email already exists") from None
            raise
        self.db.refresh(user)
        return user

    def authenticate_user(self, payload: UserLoginRequest) -> User:
        user = self.get_user_by_email(payload.email)
        password = payload.password.get_secret_value()
        error = UnauthorizedError("Invalid email or password")
        if user is None:
            _password_hash.verify(password, _dummy_hash())
            raise error

        stored_hash = user.hashed_password
        replacement = None
        try:
            if stored_hash.startswith(("$2a$", "$2b$", "$2y$")):
                # Legacy bcrypt ignores bytes after index 71. Rehash the full successful input.
                valid = _legacy_bcrypt.verify(password.encode()[:72], stored_hash)
                if valid and user.is_active:
                    replacement = _password_hash.hash(password)
            else:
                valid, replacement = _password_hash.verify_and_update(password, stored_hash)
        except (UnknownHashError, ValueError):
            raise error from None

        if not valid or not user.is_active:
            raise error
        if replacement is not None:
            user.hashed_password = replacement
            self.db.commit()
        return user
