"""Хэширование паролей (scrypt) и токены JWT."""
import base64
import hashlib
import hmac
import os
import time

import jwt

from .config import settings

_N, _R, _P = 2 ** 14, 8, 1


# Пароль хранится как scrypt-хэш со случайной солью.
def hash_password(password):
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(dk).decode()


# Сравнение хэшей за постоянное время защищает от атак по времени ответа.
def verify_password(password, stored):
    try:
        scheme, salt_b64, dk_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        salt, dk = base64.b64decode(salt_b64), base64.b64decode(dk_b64)
    except ValueError:
        return False
    test = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return hmac.compare_digest(dk, test)


# Токен JWT содержит идентификатор пользователя и срок действия.
def create_token(user_id, ttl_min=None):
    now = int(time.time())
    ttl = (ttl_min if ttl_min is not None else settings.TOKEN_TTL_MIN) * 60
    return jwt.encode({"sub": str(user_id), "iat": now, "exp": now + ttl}, settings.SECRET_KEY, algorithm="HS256")


def decode_token(token):
    """Возвращает идентификатор пользователя или None."""
    try:
        data = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        return int(data["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
