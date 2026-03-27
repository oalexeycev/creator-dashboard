from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    youtube_api_key: str = ""
    tiktok_ms_token: str = ""
    instagram_session_id: str = ""
    database_url: str = "sqlite:///./dashboard.db"
    collect_interval_hours: int = 6
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    debug: bool = False

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
