from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth.schemas import SignupIn, LoginIn, UserOut, ForgotPasswordIn, ResetPasswordIn, ChangePasswordIn
from app.auth.security import create_access_token
from app.auth.dependencies import get_current_user
from app.auth import service
from app.models.user import User
from app.email.service import send_verification_email, send_password_reset_email

router = APIRouter(prefix="/auth", tags=["auth"])

COOKIE_MAX_AGE_SECONDS = 7 * 24 * 60 * 60


def _set_auth_cookie(response: Response, user_id: str) -> None:
    token = create_access_token(user_id)
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=COOKIE_MAX_AGE_SECONDS,
    )


@router.post("/signup", response_model=UserOut)
def signup(payload: SignupIn, response: Response, db: Session = Depends(get_db)):
    if service.get_user_by_email(db, payload.email) is not None:
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    user = service.create_user(db, payload.email, payload.password)
    verification_token = service.create_verification_token(db, user.id)

    send_verification_email(user.email, str(verification_token.id))

    _set_auth_cookie(response, str(user.id))

    return UserOut(id=str(user.id), email=user.email, is_verified=user.is_verified, created_at=user.created_at.isoformat())


@router.post("/login", response_model=UserOut)
def login(payload: LoginIn, response: Response, db: Session = Depends(get_db)):
    user = service.authenticate_user(db, payload.email, payload.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Incorrect email or password.")

    _set_auth_cookie(response, str(user.id))

    return UserOut(id=str(user.id), email=user.email, is_verified=user.is_verified, created_at=user.created_at.isoformat())


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("access_token")
    return {"status": "logged out"}


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return UserOut(id=str(current_user.id), email=current_user.email, is_verified=current_user.is_verified, created_at=current_user.created_at.isoformat())


@router.post("/verify-email")
def verify_email(token: str, db: Session = Depends(get_db)):
    success = service.verify_email_token(db, token)
    if not success:
        raise HTTPException(status_code=400, detail="Invalid or expired verification link.")
    return {"status": "verified"}

@router.post("/resend-verification")
def resend_verification(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    token = service.resend_verification(db, current_user)
    if token is None:
        raise HTTPException(status_code=400, detail="Email is already verified.")

    send_verification_email(current_user.email, str(token.id))

    return {"status": "sent"}

@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordIn, db: Session = Depends(get_db)):
    user = service.get_user_by_email(db, payload.email)

    if user is not None:
        token = service.create_password_reset_token(db, user.id)
        send_password_reset_email(user.email, str(token.id))

    return {"status": "if that email exists, a reset link has been sent"}


@router.post("/reset-password")
def reset_password(payload: ResetPasswordIn, db: Session = Depends(get_db)):
    success = service.reset_password(db, payload.token, payload.new_password)
    if not success:
        raise HTTPException(status_code=400, detail="Invalid or expired reset link.")
    return {"status": "password reset"}

@router.post("/change-password")
def change_password(
    payload: ChangePasswordIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    success = service.change_password(db, current_user, payload.current_password, payload.new_password)
    if not success:
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    return {"status": "password changed"}