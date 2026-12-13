"""Consent and data rights.

GET    /consent/document      the consent text and choices (public)
GET    /me/consent            current consent state
POST   /me/consent            record a consent decision (append-only)
GET    /me/data               download everything stored about me (JSON)
DELETE /me/data               delete my study data; ?include_account=true deletes the account too
"""

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import JSONResponse
from sqlalchemy import update
from sqlalchemy.orm import Session

from .. import crud, models, schemas
from ..auth import clear_auth_cookie, require_user
from ..consent import CONSENT_DOCUMENT, CONSENT_VERSION
from ..db import get_db

router = APIRouter(tags=["privacy"])


def _consent_state(db: Session, user: models.User) -> dict:
    latest = crud.latest_consent(db, user.id)
    current = crud.current_consent(db, user.id)
    return {
        "current_version": CONSENT_VERSION,
        "needs_consent": current is None,
        "consent": schemas.ConsentOut.model_validate(latest, from_attributes=True).model_dump() if latest else None,
    }


@router.get("/consent/document")
def consent_document():
    return CONSENT_DOCUMENT


@router.get("/me/consent", response_model=schemas.ConsentStateOut)
def get_my_consent(user: models.User = Depends(require_user), db: Session = Depends(get_db)):
    return _consent_state(db, user)


@router.post("/me/consent", response_model=schemas.ConsentStateOut)
def record_consent(
    payload: schemas.ConsentIn,
    user: models.User = Depends(require_user),
    db: Session = Depends(get_db),
):
    if payload.consent_version != CONSENT_VERSION:
        raise HTTPException(status_code=409, detail="Consent document has changed; reload and review it")
    if payload.participate and not payload.age_confirmed:
        raise HTTPException(status_code=400, detail="Participants must confirm they are 18 or older")
    db.add(models.ConsentRecord(user_id=user.id, **payload.model_dump()))

    # Narrowing consent applies at once to every open session, so ingestion
    # stops even in a tab that hasn't noticed yet. Widening it never does:
    # each session re-requests what it wants.
    mine = update(models.Session).where(models.Session.user_id == user.id)
    if not (payload.participate and payload.telemetry):
        db.execute(mine.values(consent_telemetry=False))
    if not (payload.participate and payload.webcam):
        db.execute(mine.values(consent_webcam=False))
    db.commit()
    return _consent_state(db, user)


@router.get("/me/data")
def export_my_data(user: models.User = Depends(require_user), db: Session = Depends(get_db)):
    data = crud.export_user_data(db, user)
    return JSONResponse(
        data,
        headers={"Content-Disposition": 'attachment; filename="adaptive-load-tutor-my-data.json"'},
    )


@router.delete("/me/data")
def delete_my_data(
    response: Response,
    include_account: bool = False,
    user: models.User = Depends(require_user),
    db: Session = Depends(get_db),
):
    counts = crud.delete_user_data(db, user.id, include_account=include_account)
    db.commit()
    if include_account:
        clear_auth_cookie(response)
    return {"deleted": counts, "account_deleted": include_account}
