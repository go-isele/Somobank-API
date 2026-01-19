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
    jwt_secret_key: SecretStr = Field(
        default=...,  # Required field
        validation_alias="JWT_SECRET_KEY",
        description="JWT secret key for authentication"
    )
    mongodb_uri: SecretStr = Field(
        default=...,  # Required field
        validation_alias="MONGODB_URI",
        description="MongoDB connection URI"
    )
    mongodb_db_name: str = Field(
        default="galaxy",
        validation_alias="MONGODB_DB_NAME",
        description="MongoDB database name"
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
    safaricom_consumer_key: SecretStr = Field(
        default=...,  # Required field
        validation_alias="SAFARICOM_CONSUMER_KEY",
        description="Safaricom M-Pesa consumer key for Daraja API"
    )
    safaricom_consumer_secret: SecretStr = Field(
        default=...,  # Required field
        validation_alias="SAFARICOM_CONSUMER_SECRET",
        description="Safaricom M-Pesa consumer secret for Daraja API"
    )
    safaricom_shortcode: str = Field(
        default="174379",
        validation_alias="SAFARICOM_SHORTCODE",
        description="Safaricom M-Pesa business shortcode"
    )
    safaricom_passkey: SecretStr = Field(
        default=...,  # Required field
        validation_alias="SAFARICOM_PASSKEY",
        description="Safaricom M-Pesa passkey for STK Push"
    )
    safaricom_callback_url: str = Field(
        default=...,  # Required field
        validation_alias="SAFARICOM_CALLBACK_URL",
        description="Callback URL for M-Pesa STK Push responses"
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
        """Validate that API keys and sensitive fields are non-empty."""
        for field in [
            "mistral_api_key",
            "new_mistral_api_key",
            "api_key",
            "jwt_secret_key",
            "mongodb_uri",
            "safaricom_consumer_key",
            "safaricom_consumer_secret",
            "safaricom_passkey"
        ]:
            value = getattr(self, field)
            if not value or value.get_secret_value().strip() == "":
                raise ValueError(f"{field} cannot be empty")
        # Validate callback URL
        if not self.safaricom_callback_url or self.safaricom_callback_url.strip() == "":
            raise ValueError("safaricom_callback_url cannot be empty")

# Singleton instance with validation
settings = Settings()
settings.validate_keys()