from pydantic import BaseModel, Field

import uuid


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=4, max_length=50)

class UserOut(BaseModel):
    user_id: uuid.UUID
    username: str