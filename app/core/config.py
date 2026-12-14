from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_env: str = "development"
    allow_device_writes: bool = False
    device_username: str = ""
    device_password: str = ""
    device_secret: str = ""
    netbox_url: str = ""
    netbox_token: str = ""
    approval_secret: str = "change-me"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
