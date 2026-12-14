"""Служебные команды: python -m app.cli create-admin"""
import getpass
import sys

from sqlalchemy import select

from .core.db import SessionLocal, init_db
from .core.security import hash_password
from .models import User


def create_admin():
    init_db()
    email = input("Адрес администратора: ").strip().lower()
    password = getpass.getpass("Пароль (не менее 8 символов): ")
    if len(password) < 8:
        sys.exit("Пароль слишком короткий")
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email))
        if u is None:
            u = User(email=email, password_hash=hash_password(password), role="admin", max_running=10)
            db.add(u)
        else:
            u.role, u.password_hash = "admin", hash_password(password)
        db.commit()
    print("Готово")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "create-admin":
        create_admin()
    else:
        sys.exit("Команды: create-admin")
