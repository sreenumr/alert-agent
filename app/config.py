from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env",extra="ignore")

    llm_provider:str = "mock"
    data_dir : str ="./data"

settings = Settings()