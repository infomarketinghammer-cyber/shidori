"""Password reset links, sent by email to students and admins.

The link holds a random single-use token. Only its hash is stored, so reading the
database does not give anyone a working link.
"""
import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict

from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import settings
from app.core.errors import AppError
from app.core.security import hash_password
from app.db.collections import Collections
from app.models.user import Role
from app.repositories.users import UserRepository
from app.services import email

logger = logging.getLogger(__name__)

RESET_MINUTES = 60  # also the expiry of the database index
RESEND_SECONDS = 60
MAX_SENDS_PER_HOUR = 5


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _can_reset(user: Dict[str, Any]) -> bool:
    return user.get("is_active", True) and user["role"] != Role.DONOR.value  # donor login is closed


class PasswordResetService:
    def __init__(self, db: AsyncDatabase):
        self.collection = db[Collections.PASSWORD_RESETS]
        self.users = UserRepository(db)

    async def send_link(self, identifier: str) -> None:
        """Emails a reset link if the account exists and has an email address.

        Runs after the response is sent and never reports the outcome to the
        browser, so the form cannot be used to find out who has an account.
        """
        try:
            user = await self.users.get_by_identifier(identifier)
            if not user or not _can_reset(user) or not user.get("email"):
                return
            user_id = str(user["_id"])
            now = datetime.now(timezone.utc)
            recent = await self.collection.find({"user_id": user_id, "created_at": {"$gt": now - timedelta(hours=1)}}).to_list()
            if len(recent) >= MAX_SENDS_PER_HOUR or any(r["created_at"] > now - timedelta(seconds=RESEND_SECONDS) for r in recent):
                logger.info("Password reset for user %s skipped: asked too often", user_id)
                return

            token = secrets.token_urlsafe(32)
            await self.collection.insert_one({"user_id": user_id, "email": user["email"], "token_hash": _hash(token), "created_at": now})
            # After '#', so the token never reaches server logs or other sites
            link = f"{settings.FRONTEND_URL.strip().rstrip('/')}/reset-password#token={token}"
            await email.send_password_reset(user, link, RESET_MINUTES)
            logger.info("Emailed a password reset link to user %s", user_id)
        except Exception as exc:
            logger.error("Could not email a password reset link: %s", exc)

    async def reset(self, token: str, password: str) -> None:
        """Sets the new password and signs the account out everywhere."""
        now = datetime.now(timezone.utc)
        # Claimed atomically, so a link works only once
        request = await self.collection.find_one_and_update(
            {"token_hash": _hash(token), "used_at": None, "created_at": {"$gt": now - timedelta(minutes=RESET_MINUTES)}},
            {"$set": {"used_at": now}},
        )
        user = await self.users.get(request["user_id"]) if request else None
        # A link sent to an address the account no longer uses must not work
        if not user or not _can_reset(user) or user.get("email") != request["email"]:
            raise AppError("auth.reset_invalid")

        user_id = str(user["_id"])
        # Login tokens store whole seconds, so compare against a whole second
        await self.users.update(user_id, {"password_hash": hash_password(password), "password_changed_at": now.replace(microsecond=0)})
        await self.collection.update_many({"user_id": user_id, "used_at": None}, {"$set": {"used_at": now}})
