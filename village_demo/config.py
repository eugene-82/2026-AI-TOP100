import os

from .providers import ApiProvider, FileProvider, MockProvider


def configured_provider():
    mode = os.getenv("DATA_MODE", "API").upper()
    demo = os.getenv("DEMO_MODE", "off").lower() in ("true", "on", "1")
    production = os.getenv("APP_ENV", "development").lower() == "production"
    if mode == "MOCK":
        if production or not demo:
            raise PermissionError("Mock disabled")
        return MockProvider(True)
    if mode == "FILE":
        return FileProvider(os.environ["DATA_FILE"], demo_mode=demo and not production)
    if mode == "API":
        return ApiProvider()
    raise ValueError("Unknown DATA_MODE")
