"""Зависимости FastAPI: сессия БД и текущий пользователь."""
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.security import decode_token
from ..models import User

bearer = HTTPBearer(auto_error=False)


# Пользователь определяется по токену JWT; заблокированный пользователь отклоняется.
def current_user(cred: HTTPAuthorizationCredentials = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if cred is None:
        raise HTTPException(401, detail={"code": "unauthorized", "message": "Требуется вход в систему"})
    uid = decode_token(cred.credentials)
    user = db.get(User, uid) if uid is not None else None
    if user is None or not user.is_active:
        raise HTTPException(401, detail={"code": "unauthorized", "message": "Недействительный токен"})
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, detail={"code": "forbidden", "message": "Нужны права администратора"})
    return user
