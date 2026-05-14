from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update

from app.db.session import get_db
from app.models.user import UserORM

from app.models.user_refresh_token import UserRefreshTokenORM

from app.core.security import pwd_context, create_access_token, create_refresh_token
from app.core.config import settings

from app.schemas.users import UserLogin, TokenResponse, RefreshRequest

from app.api.responses import OK, UNAUTHORIZED, NOT_FOUND, VALIDATION_ERROR, INTERNAL_ERROR

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/login",
    response_model=TokenResponse,
    responses={
        **OK,
        **UNAUTHORIZED,
        **VALIDATION_ERROR,
        **INTERNAL_ERROR
    }
)
async def login(payload: UserLogin, db: AsyncSession = Depends(get_db)):
    stmt = select(UserORM).where(UserORM.username == payload.username)
    user = (await db.execute(stmt)).scalar_one_or_none()
    if not user or not pwd_context.verify(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    access_token = create_access_token(data={"sub": str(user.id), "role": user.role.value})
    rfrsh_token = create_refresh_token()
    expires_at = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    # Отзываем все предыдущие refresh токены пользователя
    await db.execute(
        update(UserRefreshTokenORM)
        .where(UserRefreshTokenORM.user_id == user.id, UserRefreshTokenORM.revoked == False)
        .values(revoked=True)
    )

    db_refresh = UserRefreshTokenORM(
        user_id=user.id,
        token=rfrsh_token,
        expires_at=expires_at,
        revoked=False
    )
    db.add(db_refresh)
    await db.commit()

    return TokenResponse(access_token=access_token, refresh_token=rfrsh_token)


@router.post(
    "/refresh",
    response_model=TokenResponse,
    responses={
        **OK,
        **UNAUTHORIZED,
        **VALIDATION_ERROR,
        **INTERNAL_ERROR
    }
)
async def refresh_token(payload: RefreshRequest, db: AsyncSession = Depends(get_db)):
    stmt = select(UserRefreshTokenORM).where(
        UserRefreshTokenORM.token == payload.refresh_token,
        UserRefreshTokenORM.revoked == False,
        UserRefreshTokenORM.expires_at > datetime.now(timezone.utc)
    )
    result = await db.execute(stmt)
    refresh_obj = result.scalar_one_or_none()
    if not refresh_obj:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")

    user = await db.get(UserORM, refresh_obj.user_id)
    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    new_access_token = create_access_token(data={"sub": str(user.id), "role": user.role.value})
    return TokenResponse(access_token=new_access_token, refresh_token=payload.refresh_token)


@router.post(
    "/logout",
    responses={
        **OK,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **VALIDATION_ERROR,
        **INTERNAL_ERROR
    }
)
async def logout(payload: RefreshRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        update(UserRefreshTokenORM)
        .where(UserRefreshTokenORM.token == payload.refresh_token)
        .values(revoked=True)
    )
    await db.commit()
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Refresh token not found")
    return {"status": "ok"}
