from pydantic import BaseModel
from datetime import datetime
from app.models.user import UserRole

class UserLogin(BaseModel):
    username: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"