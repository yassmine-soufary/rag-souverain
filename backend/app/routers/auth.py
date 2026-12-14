from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm

from app.users import authenticate_user, users
from app.security import create_access_token, get_current_user

router = APIRouter(tags=["Authentication"])


@router.post("/login")
def login(form_data: OAuth2PasswordRequestForm = Depends()):
    user = authenticate_user(
        form_data.username,
        form_data.password
    )

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Identifiants incorrects",
            headers={"WWW-Authenticate": "Bearer"}
        )

    token = create_access_token(user["username"])

    return {
        "access_token": token,
        "token_type": "bearer"
    }


@router.get("/me")
def me(username: str = Depends(get_current_user)):
    if username not in users:
        raise HTTPException(status_code=401, detail="Utilisateur inconnu")
    return {"username": username, "role": users[username]["role"]}
