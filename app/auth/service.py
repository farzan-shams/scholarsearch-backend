import uuid
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models.user import User
from app.models.email_verification_token import EmailVerificationToken
from app.auth.security import hash_password, verify_password
from app.models.password_reset_token import PasswordResetToken

PASSWORD_RESET_TOKEN_EXPIRE_MINUTES = 60
VERIFICATION_TOKEN_EXPIRE_HOURS = 24


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.query(User).filter(User.email == email).first()


def create_user(db: Session, email: str, password: str) -> User:
    user = User(
        email=email,
        hashed_password=hash_password(password),
        is_verified=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    user = get_user_by_email(db, email)
    if user is None:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user


def create_verification_token(db: Session, user_id: uuid.UUID) -> EmailVerificationToken:
    token = EmailVerificationToken(
        user_id=user_id,
        expires_at=datetime.utcnow() + timedelta(hours=VERIFICATION_TOKEN_EXPIRE_HOURS),
        used=False,
    )
    db.add(token)
    db.commit()
    db.refresh(token)
    return token


def verify_email_token(db: Session, token_id: str) -> bool:
    try:
        parsed_id = uuid.UUID(token_id)
    except ValueError:
        return False

    token = db.query(EmailVerificationToken).filter(
        EmailVerificationToken.id == parsed_id
    ).first()

    if token is None or token.used or token.expires_at < datetime.utcnow():
        return False

    token.used = True
    user = db.query(User).filter(User.id == token.user_id).first()
    user.is_verified = True
    db.commit()
    return True

def resend_verification(db: Session, user: User) -> EmailVerificationToken | None:
    if user.is_verified:
        return None
    return create_verification_token(db, user.id)

def create_password_reset_token(db: Session, user_id: uuid.UUID) -> PasswordResetToken:
    token = PasswordResetToken(
        user_id=user_id,
        expires_at=datetime.utcnow() + timedelta(minutes=PASSWORD_RESET_TOKEN_EXPIRE_MINUTES),
        used=False,
    )
    db.add(token)
    db.commit()
    db.refresh(token)
    return token

def reset_password(db: Session, token_id: str, new_password: str) -> bool:
    try:
        parsed_id = uuid.UUID(token_id)
    except ValueError:
        return False

    token = db.query(PasswordResetToken).filter(
        PasswordResetToken.id == parsed_id
    ).first()

    if token is None or token.used or token.expires_at < datetime.utcnow():
        return False

    user = db.query(User).filter(User.id == token.user_id).first()
    if user is None:
        return False

    user.hashed_password = hash_password(new_password)
    token.used = True

    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.id != token.id,
        PasswordResetToken.used == False,
    ).update({"used": True})

    db.commit()
    return True

def change_password(db: Session, user: User, current_password: str, new_password: str) -> bool:
    if not verify_password(current_password, user.hashed_password):
        return False
    user.hashed_password = hash_password(new_password)
    db.commit()
    return True
