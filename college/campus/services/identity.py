"""Identity verification for integrations.

A connected app (Kairos) sends the name and PRN / staff ID a person typed. If they match a record,
a 6-digit code goes to the college email on file; the person types it back into the app, which
verifies it here. Knowing someone's name and PRN is therefore not enough to read their records.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from campus.config import utcnow
from campus.mailer import send_email
from campus.models import IdentityChallenge, Staff, Student, User

CODE_TTL = timedelta(minutes=10)
MAX_ATTEMPTS = 5
MAX_CHALLENGES_PER_HOUR = 5
HONORIFICS = {"prof", "dr", "mr", "mrs", "ms", "miss", "shri", "smt"}
NO_MATCH = "No college record matches that name and ID. Check both and try again."


class IdentityError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def normalise_name(name: str) -> list[str]:
    words = re.sub(r"[^a-z\s]", " ", name.casefold()).split()
    return [w for w in words if w not in HONORIFICS]


def names_match(typed: str, on_record: str) -> bool:
    a, b = normalise_name(typed), normalise_name(on_record)
    if not a or not b:
        return False
    return a == b or (a[0] == b[0] and a[-1] == b[-1])  # tolerate a missing middle name


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    visible = local[:2] if len(local) > 3 else local[:1]
    return f"{visible}{'*' * max(3, len(local) - len(visible) - 1)}{local[-1] if len(local) > 3 else ''}@{domain}"


def _digest(challenge_id: str, code: str) -> str:
    return hashlib.sha256(f"{challenge_id}:{code}".encode()).hexdigest()


def find_person(db: Session, kind: str, identifier: str) -> User | None:
    identifier = identifier.strip().upper()
    if kind == "student":
        student = db.scalar(select(Student).where(func.upper(Student.prn) == identifier))
        return student.user if student else None
    if kind == "staff":
        staff = db.scalar(select(Staff).where(func.upper(Staff.staff_id) == identifier))
        return staff.user if staff else None
    raise IdentityError("Unknown identity type.")


def start(db: Session, kind: str, identifier: str, full_name: str, app_name: str = "Kairos") -> IdentityChallenge:
    identifier = identifier.strip().upper()
    recent = db.scalar(select(func.count(IdentityChallenge.id)).where(
        IdentityChallenge.identifier == identifier, IdentityChallenge.created_at > utcnow() - timedelta(hours=1)))
    if recent >= MAX_CHALLENGES_PER_HOUR:
        raise IdentityError("Too many attempts for this ID. Try again in an hour.", status=429)
    user = find_person(db, kind, identifier)
    if user is None or not user.is_active or not names_match(full_name, user.full_name):
        raise IdentityError(NO_MATCH, status=404)
    challenge_id = str(uuid.uuid4())
    code = f"{secrets.randbelow(1_000_000):06d}"
    challenge = IdentityChallenge(id=challenge_id, kind=kind, identifier=identifier,
                                  code_hash=_digest(challenge_id, code), sent_to=user.email,
                                  expires_at=utcnow() + CODE_TTL)
    db.add(challenge)
    send_email(db, user.email, f"Your {app_name} verification code: {code}",
               f"Hello {user.full_name},\n\n{app_name} asked to connect to your DIE Campus records "
               f"(ID {identifier}).\n\nYour verification code is {code}. It expires in 10 minutes.\n\n"
               "If this wasn't you, ignore this email — nothing is shared without the code.\n\n— DIE Campus")
    db.commit()
    return challenge


def verify(db: Session, challenge_id: str, code: str) -> IdentityChallenge:
    challenge = db.get(IdentityChallenge, challenge_id)
    if challenge is None or challenge.verified_at is not None:
        raise IdentityError("This verification request is no longer valid. Start again.", status=410)
    if challenge.expires_at < utcnow():
        raise IdentityError("The code has expired. Request a new one.", status=410)
    if challenge.attempts >= MAX_ATTEMPTS:
        raise IdentityError("Too many wrong codes. Request a new one.", status=429)
    challenge.attempts += 1
    if not hmac.compare_digest(challenge.code_hash, _digest(challenge.id, "".join(code.split()))):
        db.commit()
        left = MAX_ATTEMPTS - challenge.attempts
        raise IdentityError(f"That code is not right. {left} attempt{'s' if left != 1 else ''} left.")
    challenge.verified_at = utcnow()
    db.commit()
    return challenge
