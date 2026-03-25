from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    DATABASE_URL: str
    # другие настройки (JWT и т.д.)

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"

settings = Settings()



app_name = 'Hawkbit-analogue'
artifacts_dir = './data/artifacts'
