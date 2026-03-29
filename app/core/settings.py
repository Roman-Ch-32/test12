from functools import lru_cache

from pydantic import computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file='.env',
        env_file_encoding='utf-8',
        env_prefix='APP_',
        extra='ignore',
    )

    app_name: str = 'payment-service'
    app_host: str = '0.0.0.0'
    app_port: int = 8000
    log_level: str = 'INFO'

    api_key: str = 'super-secret-key'

    postgres_host: str = 'postgres'
    postgres_port: int = 5432
    postgres_db: str = 'payments'
    postgres_user: str = 'payments'
    postgres_password: str = 'payments'

    rabbitmq_host: str = 'rabbitmq'
    rabbitmq_port: int = 5672
    rabbitmq_user: str = 'guest'
    rabbitmq_password: str = 'guest'

    outbox_poll_interval_seconds: int = 2
    max_processing_attempts: int = 3
    webhook_timeout_seconds: float = 5.0

    @computed_field
    @property
    def database_dsn(self) -> str:
        return (
            'postgresql+asyncpg://'
            f'{self.postgres_user}:{self.postgres_password}'
            f'@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}'
        )

    @computed_field
    @property
    def rabbitmq_dsn(self) -> str:
        return (
            'amqp://'
            f'{self.rabbitmq_user}:{self.rabbitmq_password}'
            f'@{self.rabbitmq_host}:{self.rabbitmq_port}/'
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings: Settings = get_settings()
