from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    db_host: str = "shared-mysql"
    db_port: int = 3306
    db_name: str = "boatrace"
    db_user: str = "boatrace_ro"
    db_password: str = ""
    adopted_run_id: str = ""

    @property
    def selected_run_id(self) -> str | None:
        value = self.adopted_run_id.strip()
        return value or None

    @property
    def database_url(self) -> str:
        return (
            f"mysql+pymysql://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}?charset=utf8mb4"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
