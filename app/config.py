from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent 
ENV_FILE = APP_DIR / ".env"   

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE,extra="ignore")

    llm_provider:str = "mock"
    ollama_model: str = "qwen2.5:7b"
    ollama_base_url: str = "http://localhost:11434"


    data_dir : str ="./data"

settings = Settings()