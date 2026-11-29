from collections.abc import Callable
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from .db import get_db
from .models import AuditLog, Role, User
from .security import decode_token

oauth2 = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

Db = Annotated[Session, Depends(get_db)]


def user_from_token(db: Session, token: str) -> User | None:
    try:
        user_id = int(decode_token(token)["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
    user = db.get(User, user_id)
    return user if user and user.is_active else None


def current_user(db: Db, token: Annotated[str, Depends(oauth2)]) -> User:
    user = user_from_token(db, token)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token",
                            headers={"WWW-Authenticate": "Bearer"})
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require(*roles: Role) -> Callable[[User], User]:
    def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not allowed for your role")
        return user

    return check


Staff = Annotated[User, Depends(require(Role.clinician, Role.admin))]
Admin = Annotated[User, Depends(require(Role.admin))]
Reviewer = Annotated[User, Depends(require(Role.insurance_reviewer, Role.admin))]


def ensure_can_view_patient(user: User, patient_id: int) -> None:
    """Staff see everyone; a patient sees only their own record. 404 (not 403) so ids aren't probeable."""
    if user.role == Role.patient and user.patient_id != patient_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Patient not found")


def audit(db: Session, user: User | None, action: str, entity: str | None = None,
          entity_id: int | None = None, **detail: object) -> None:
    """Adds an audit row to the session; the caller's commit saves it. Never pass PHI in detail."""
    db.add(AuditLog(user_id=user.id if user else None, action=action, entity=entity,
                    entity_id=entity_id, detail=detail or None))
