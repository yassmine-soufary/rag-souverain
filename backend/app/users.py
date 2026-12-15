import os

from app.security import hash_password, verify_password

users = {
    "admin": {
        "username": "admin",
        "hashed_password": hash_password(
            os.environ["ADMIN_PASSWORD"]
        ),
        "role": "admin"
    },
    "user1": {
        "username": "user1",
        "hashed_password": hash_password(
            os.environ["USER1_PASSWORD"]
        ),
        "role": "user"
    }
}


if os.getenv("USER2_PASSWORD"):
    users["user2"] = {"username": "user2", "hashed_password": hash_password(os.environ["USER2_PASSWORD"]), "role": "user"}


def authenticate_user(username: str, password: str):
    user = users.get(username)

    if not user:
        return None

    if not verify_password(password, user["hashed_password"]):
        return None

    return user
