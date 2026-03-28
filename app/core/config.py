from pydantic_settings import BaseSettings
from typing import ClassVar


class Settings(BaseSettings):
    DATABASE_URL: str
    # другие настройки (JWT и т.д.)

    artifacts_dir: ClassVar[str] = './data/artifacts'
    app_name: ClassVar[str] = 'HawkBit-Analogue'

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()

