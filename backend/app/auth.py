import hashlib
import os
import re
import secrets
import sqlite3
import time
from dataclasses import dataclass
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from pydantic import Field, field_validator

from .schemas import StrictModel
from .storage import Storage

COOKIE_NAME = "parlons_login"
SESSION_SECONDS = 7 * 24 * 60 * 60
PASSWORD_HASHER = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class AuthError(Exception):
    def __init__(self, detail: str, status: int):
        self.detail = detail
        self.status = status


class Credentials(StrictModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        email = value.strip().lower()
        if not re.fullmatch(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z]{2,63}", email):
            raise ValueError("Enter a valid email address.")
        return email


class SignupRequest(Credentials):
    password: str = Field(min_length=12, max_length=128)
    admin_setup_token: str = Field(default="", max_length=256)


class User(StrictModel):
    id: str
    email: str
    is_admin: bool


@dataclass(frozen=True)
class Login:
    token: str
    csrf: str
    user: User
    expires_at: int


class Auth:
    def __init__(self, storage: Storage):
        self.storage = storage
        self.secure_cookie = os.getenv("AUTH_COOKIE_SECURE", "false").lower() == "true"
        self.admin_email = os.getenv("AUTH_ADMIN_EMAIL", "").strip().lower()
        self.admin_setup_token = os.getenv("AUTH_ADMIN_SETUP_TOKEN", "")
        if self.admin_setup_token and len(self.admin_setup_token) < 32:
            raise ValueError("AUTH_ADMIN_SETUP_TOKEN must be at least 32 characters")
        self.dummy_hash = PASSWORD_HASHER.hash(secrets.token_urlsafe(32))
        with storage.connect() as connection:
            connection.executescript(
                "CREATE TABLE IF NOT EXISTS users ("
                "id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,"
                "is_admin INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL);"
                "CREATE TABLE IF NOT EXISTS logins ("
                "token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, csrf TEXT NOT NULL,"
                "expires_at INTEGER NOT NULL);"
                "CREATE INDEX IF NOT EXISTS logins_user ON logins(user_id);"
                "CREATE TABLE IF NOT EXISTS auth_limits ("
                "bucket TEXT PRIMARY KEY, attempts INTEGER NOT NULL, resets_at INTEGER NOT NULL);"
                "CREATE TABLE IF NOT EXISTS app_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);"
            )

    def rate_limit(self, address: str, email: str) -> None:
        now = int(time.time())
        buckets = [(digest("ip:" + address), 30), (digest("email:" + email), 10)]
        limited = False
        with self.storage.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("DELETE FROM auth_limits WHERE resets_at <= ?", (now,))
            for bucket, maximum in buckets:
                row = connection.execute(
                    "SELECT attempts FROM auth_limits WHERE bucket = ?", (bucket,),
                ).fetchone()
                if row and row[0] >= maximum:
                    limited = True
            if not limited:
                for bucket, _ in buckets:
                    connection.execute(
                        "INSERT INTO auth_limits VALUES (?, 1, ?) ON CONFLICT(bucket) "
                        "DO UPDATE SET attempts = attempts + 1",
                        (bucket, now + 15 * 60),
                    )
        if limited:
            raise AuthError("Too many account attempts. Wait 15 minutes before trying again.", 429)

    def signup(self, body: SignupRequest, address: str) -> Login:
        self.rate_limit(address, body.email)
        if not body.password.strip():
            raise AuthError("Choose a password with at least 12 characters, not only spaces.", 422)
        is_admin = bool(self.admin_email and body.email == self.admin_email)
        if is_admin and (
            not self.admin_setup_token
            or not secrets.compare_digest(body.admin_setup_token.encode(), self.admin_setup_token.encode())
        ):
            raise AuthError("This account requires the administrator setup secret.", 403)
        password_hash = PASSWORD_HASHER.hash(body.password)
        user = User(id=str(uuid4()), email=body.email, is_admin=is_admin)
        try:
            with self.storage.connect() as connection:
                connection.execute(
                    "INSERT INTO users VALUES (?, ?, ?, ?, ?)",
                    (user.id, user.email, password_hash, int(is_admin), int(time.time())),
                )
        except sqlite3.IntegrityError as error:
            raise AuthError("This account could not be created. Try signing in instead.", 409) from error
        return self.create_login(user)

    def signin(self, body: Credentials, address: str) -> Login:
        self.rate_limit(address, body.email)
        with self.storage.connect() as connection:
            row = connection.execute(
                "SELECT id, email, is_admin, password_hash FROM users WHERE email = ?", (body.email,),
            ).fetchone()
        password_hash = row[3] if row else self.dummy_hash
        try:
            PASSWORD_HASHER.verify(password_hash, body.password)
        except VerificationError as error:
            raise AuthError("Email or password is incorrect.", 401) from error
        if row is None:
            raise AuthError("Email or password is incorrect.", 401)
        user = User(id=row[0], email=row[1], is_admin=bool(row[2]))
        if PASSWORD_HASHER.check_needs_rehash(password_hash):
            with self.storage.connect() as connection:
                connection.execute(
                    "UPDATE users SET password_hash = ? WHERE id = ?",
                    (PASSWORD_HASHER.hash(body.password), user.id),
                )
        return self.create_login(user)

    def create_login(self, user: User) -> Login:
        login = Login(
            token=secrets.token_urlsafe(32), csrf=secrets.token_urlsafe(32),
            user=user, expires_at=int(time.time()) + SESSION_SECONDS,
        )
        with self.storage.connect() as connection:
            connection.execute("DELETE FROM logins WHERE expires_at <= ?", (int(time.time()),))
            connection.execute(
                "INSERT INTO logins VALUES (?, ?, ?, ?)",
                (digest(login.token), user.id, login.csrf, login.expires_at),
            )
        return login

    def authenticate(self, token: str) -> Login | None:
        if not token or len(token) > 128:
            return None
        with self.storage.connect() as connection:
            row = connection.execute(
                "SELECT u.id, u.email, u.is_admin, l.csrf, l.expires_at FROM logins l "
                "JOIN users u ON u.id = l.user_id WHERE l.token_hash = ? AND l.expires_at > ?",
                (digest(token), int(time.time())),
            ).fetchone()
        if row is None:
            return None
        return Login(
            token=token, csrf=row[3], user=User(id=row[0], email=row[1], is_admin=bool(row[2])),
            expires_at=row[4],
        )

    def logout(self, token: str) -> None:
        with self.storage.connect() as connection:
            connection.execute("DELETE FROM logins WHERE token_hash = ?", (digest(token),))

    def legacy_count(self, user: User) -> int:
        if not user.is_admin:
            return 0
        with self.storage.connect() as connection:
            imported = connection.execute(
                "SELECT 1 FROM app_metadata WHERE key = 'legacy_imported'",
            ).fetchone()
            if imported:
                return 0
            return connection.execute(
                "SELECT COUNT(*) FROM sessions WHERE owner_id IS NULL",
            ).fetchone()[0]

    def import_legacy(self, user: User) -> int:
        if not user.is_admin:
            raise AuthError("Only the configured administrator can import local history.", 403)
        with self.storage.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute(
                "SELECT 1 FROM app_metadata WHERE key = 'legacy_imported'",
            ).fetchone():
                raise AuthError("Local history was already imported.", 409)
            result = connection.execute(
                "UPDATE sessions SET owner_id = ? WHERE owner_id IS NULL", (user.id,),
            )
            connection.execute(
                "INSERT INTO app_metadata VALUES ('legacy_imported', ?)", (user.id,),
            )
        return result.rowcount
