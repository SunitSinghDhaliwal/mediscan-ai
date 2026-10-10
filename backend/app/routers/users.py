from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from ..deps import Admin, Db, audit
from ..models import Patient, Role, User
from ..schemas import UserCreate, UserOut, UserUpdate
from ..security import hash_password

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("", response_model=list[UserOut])
def list_users(db: Db, admin: Admin) -> list[User]:
    return list(db.scalars(select(User).order_by(User.id)))


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, db: Db, admin: Admin) -> User:
    email = body.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "A user with this email already exists")
    if body.role == Role.patient:
        if body.patient_id is None or db.get(Patient, body.patient_id) is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Patient accounts need an existing patient_id")
        if db.scalar(select(User.id).where(User.patient_id == body.patient_id)):
            raise HTTPException(status.HTTP_409_CONFLICT, "This patient already has an account")
    elif body.patient_id is not None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Only patient accounts link to a patient")
    user = User(email=email, full_name=body.full_name, password_hash=hash_password(body.password),
                role=body.role, patient_id=body.patient_id)
    db.add(user)
    db.flush()
    audit(db, admin, "create_user", "user", user.id, role=body.role.value)
    db.commit()
    return user


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, db: Db, admin: Admin) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if body.is_active is not None:
        if user.id == admin.id and not body.is_active:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "You cannot deactivate yourself")
        user.is_active = body.is_active
    if body.password is not None:
        user.password_hash = hash_password(body.password)
    audit(db, admin, "update_user", "user", user.id, fields=sorted(body.model_dump(exclude_none=True)))
    db.commit()
    return user
