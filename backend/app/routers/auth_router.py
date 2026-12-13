from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from .. import crud, models, schemas
from ..auth import (
    clear_auth_cookie,
    create_access_token,
    hash_password,
    require_user,
    set_auth_cookie,
    verify_password,
)
from ..db import get_db

router = APIRouter(prefix="/auth", tags=["auth"])


def _user_out(user: models.User) -> dict:
    return {"id": user.id, "email": user.email, "display_name": user.display_name, "role": user.role}


@router.post("/register", response_model=schemas.TokenOut)
def register(payload: schemas.UserRegister, response: Response, db: Session = Depends(get_db)):
    if len(payload.password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
    existing = crud.get_user_by_email(db, payload.email)
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    # Self-registration always creates a student; roles are granted by an admin.
    user = crud.create_user(db, payload.email, payload.display_name, hash_password(payload.password))
    db.commit()
    token = create_access_token({"sub": user.id})
    set_auth_cookie(response, token)
    return {"access_token": token, "token_type": "bearer"}


@router.post("/login", response_model=schemas.TokenOut)
def login(payload: schemas.UserLogin, response: Response, db: Session = Depends(get_db)):
    user = crud.get_user_by_email(db, payload.email)
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    token = create_access_token({"sub": user.id})
    set_auth_cookie(response, token)
    return {"access_token": token, "token_type": "bearer"}


@router.post("/logout")
def logout(response: Response):
    clear_auth_cookie(response)
    return {"ok": True}


@router.get("/me", response_model=schemas.UserOut)
def me(user: models.User = Depends(require_user)):
    return _user_out(user)


@router.get("/me/solved", response_model=list[str])
def me_solved(user: models.User = Depends(require_user), db: Session = Depends(get_db)):
    """Return all problem IDs this user has correctly solved across all sessions."""
    return crud.get_user_solved_problem_ids(db, user.id)
