from pydantic_settings import BaseSettings
from typing import ClassVar, Literal
from pathlib import Path


def find_project_root() -> Path:
    """Ищет директорию с корнем проекта, поднимаясь от текущего файла вверх."""
    current = Path(__file__).resolve().parent
    for parent in current.parents:
        if parent.name == "Diplom":
            return parent

    raise RuntimeError("Не удалось найти корень проекта 'Diplom'")


class Settings(BaseSettings):
    DATABASE_URL: str

    # Настройки хранения
    STORAGE_KIND: Literal["s3","local"] = 's3'

    # Локальное хранения
    BASE_DIR: ClassVar[Path] = find_project_root()
    LOCAL_STORAGE_PATH: ClassVar[str] = './data/artifacts' # От корня проекта

    # S3 storage (Cloud.ru)
    S3_ENDPOINT_URL: str
    S3_BUCKET_NAME: str
    S3_ACCESS_KEY: str
    S3_SECRET_KEY: str
    S3_REGION: str
    S3_PRESIGNED_URL_EXPIRATION: ClassVar[int] = 600  # секунды

    # JWT и Refresh token
    JWT_SECRET_KEY: str
    ACCESS_TOKEN_EXPIRE_MINUTES: ClassVar[int] = 30
    REFRESH_TOKEN_EXPIRE_DAYS: ClassVar[int] = 7

    # Подпись к файлам
    SIGNATURE_PRIVATE_KEY_PATH: str = "app/core/secrets/private.pem"
    SIGNATURE_PUBLIC_KEY_PATH: str = "app/core/secrets/public.pem"

    app_name: ClassVar[str] = 'Diplom OTA Server'

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()

