from app.config import get_settings
from app.infra.api.app import create_app

app = create_app(get_settings())
