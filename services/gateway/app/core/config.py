from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_env : str = "development"

    database_url : str = (
        "postgresql+asyncpg://tomato:tomato_dev@localhost:5432/tomato"
    )

    redis_url : str = "redis://localhost:6379/0"
    qdrant_url : str = "http://localhost:6333"
    qdrant_api_key: str = ""
    cors_origins: str = "http://localhost:5173"

    gemini_api_key: str = ""
    groq_api_key: str = ""

    gemini_base_url: str = (
        "https://generativelanguage.googleapis.com/v1beta/openai/"
    )
    groq_base_url: str = "https://api.groq.com/openai/v1"

    gemini_model: str = ""
    groq_model: str = ""

    gemini_input_price_per_million_inr: float = 0
    gemini_output_price_per_million_inr: float = 0

    groq_input_price_per_million_inr: float = 0
    groq_output_price_per_million_inr: float = 0

    enable_eval_test_hooks: bool = True
    admin_api_key: str = ""

    mock_provider_enabled: bool = False
    mock_provider_delay_ms: int = 100
    mock_provider_error_status: int = 0

    model_config = SettingsConfigDict(
        env_file= ".env",
        extra= "ignore",
    )


settings = Settings()
