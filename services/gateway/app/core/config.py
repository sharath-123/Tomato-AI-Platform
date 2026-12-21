from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_env : str = "development"

    database_url : str = (
        "postgresql+asyncpg://tomato:tomato_dev@localhost:5432/tomato"
    )

    redis_url : str = "redis://localhost:6379/0"
    qdrant_url : str = "http://localhost:6333"

    gemini_api_key: str = ""
    groq_api_key: str = ""

    gemini_base_url: str = (
        "https://generativelanguage.googleapis.com/v1beta/openai/"
    )
    groq_base_url: str = "https://api.groq.com/openai/v1"

    gemini_model: str = ""
    groq_model: str = ""

    enable_eval_test_hooks: bool = True

    model_config = SettingsConfigDict(
        env_file= ".env",
        extra= "ignore",
    )

settings = Settings()