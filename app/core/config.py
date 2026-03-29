from pydantic_settings import BaseSettings
from typing import ClassVar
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
    # другие настройки (JWT и т.д.)

    BASE_DIR: ClassVar[Path] = find_project_root()
    artifacts_dir: ClassVar[str] = './data/artifacts'
    app_name: ClassVar[str] = 'HawkBit-Analogue'

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()

