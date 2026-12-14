from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.security import create_token, hash_password, verify_password
from ..models import User
from ..schemas import Credentials, TokenOut, UserOut
from .deps import current_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=UserOut, status_code=201)
# Регистрация: адрес приводится к нижнему регистру, повтор адреса даёт ответ 409.
def register(data: Credentials, db: Session = Depends(get_db)):
    email = data.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, detail={"code": "email_taken", "message": "Этот адрес уже зарегистрирован"})
    user = User(email=email, password_hash=hash_password(data.password))
    db.add(user)
    db.commit()
    return user


@router.post("/login", response_model=TokenOut)
# Одинаковое сообщение для неверного адреса и пароля не раскрывает существование учётной записи.
def login(data: Credentials, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if user is None or not user.is_active or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, detail={"code": "bad_credentials", "message": "Неверный адрес или пароль"})
    return TokenOut(access_token=create_token(user.id))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user
