from pydantic_settings import BaseSettings
from pydantic import Field, SecretStr
from typing import Optional
import os

class Settings(BaseSettings):
    """Configuration settings for the FastAPI application."""
    mistral_api_key: SecretStr = Field(
        default=...,  # Required field
        validation_alias="MISTRAL_API_KEY",
        description="Mistral API key for legacy endpoints"
    )
    new_mistral_api_key: SecretStr = Field(
        default=...,  # Required field
        validation_alias="NEW_MISTRAL_API_KEY",
        description="New Mistral API key for lesson plan generation"
    )
    api_key: SecretStr = Field(
        default=...,  # Required field
        validation_alias="API_KEY",
        description="API key for authentication"
    )
    debug: bool = Field(
        default=False,
        validation_alias="DEBUG",
        description="Enable debug mode"
    )
    port: int = Field(
        default=5060,
        validation_alias="PORT",
        description="Port for FastAPI server"
    )
    environment: str = Field(
        default="development",
        validation_alias="ENVIRONMENT",
        description="Environment (development, production, testing)"
    )
    model_name: str = Field(
        default="open-mixtral-8x7b", 
        validation_alias="MODEL_NAME", 
        description="MistralAI LLM model name"
    )
    embed_model_name: str = Field(
        default="mistral-embed", 
        validation_alias="EMBED_MODEL_NAME",
        description="MistralAI embedding model name"
    )
    chunk_size: int = Field(
        default=512, 
        validation_alias="CHUNK_SIZE", 
        description="Chunk size for llama_index text splitting"
    )
    
    

    class Config:
        env_file = (
            ".env.test" if os.getenv("ENVIRONMENT") == "testing" else
            ".env.prod" if os.getenv("ENVIRONMENT") == "production" else
            ".env"
        )
        env_file_encoding = "utf-8"
        case_sensitive = False  # Allow case-insensitive env variable names

    def validate_keys(self):
        """Validate that API keys are non-empty."""
        for field in ["mistral_api_key", "new_mistral_api_key", "api_key"]:
            value = getattr(self, field)
            if not value or value.get_secret_value().strip() == "":
                raise ValueError(f"{field} cannot be empty")

# Singleton instance with validation
settings = Settings()
settings.validate_keys()