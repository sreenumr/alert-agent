from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent 
ENV_FILE = APP_DIR / ".env"   

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE,extra="ignore")

    llm_provider:str = "mock"
    ollama_model: str = "<your-model>"
    ollama_base_url: str = "<your-url>"


    data_dir : str ="./data"

settings = Settings()