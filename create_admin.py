
from getpass import getpass
from database import SessionLocal
from models import User
from auth import hash_password

db = SessionLocal()

try:
    email = "admin@qanat.kz"

    existing = db.query(User).filter(
        User.email == email
    ).first()

    if existing:
        print("Бұл аккаунт бұрыннан бар")
    else:
        password = getpass("Admin password: ")

        if len(password) < 12:
            print("Құпиясөз кемінде 12 таңба болу керек")
        else:
            admin = User(
                name="Administrator",
                email=email,
                password=hash_password(password),
                role="admin"
            )

            db.add(admin)
            db.commit()

            print("Әкімші сәтті құрылды!")

finally:
    db.close()
