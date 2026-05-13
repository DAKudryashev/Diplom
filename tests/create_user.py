import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.core.config import settings
from app.models.user import UserORM
from app.core.security import pwd_context


async def create_user(username: str, password: str, role: str = "write"):
    engine = create_async_engine(settings.DATABASE_URL)
    async_session = async_sessionmaker(engine, expire_on_commit=False)
    async with async_session() as session:
        from sqlalchemy import select
        result = await session.execute(select(UserORM).where(UserORM.username == username))
        if result.scalar_one_or_none():
            print(f"User {username} already exists")
            return
        user = UserORM(
            username=username,
            password_hash=pwd_context.hash(password),
            role=role
        )
        session.add(user)
        await session.commit()
        print(f"User {username} created with role {role}")


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 4:
        print("Usage: python scripts/create_user.py <username> <password> <read|write>")
        sys.exit(1)
    username, password, role = sys.argv[1], sys.argv[2], sys.argv[3]
    asyncio.run(create_user(username, password, role))