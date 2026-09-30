import pytest
from pydantic import ValidationError

from app.config import DEV_JWT_SECRET, Settings

STRONG = "x" * 48


@pytest.mark.parametrize("secret", [DEV_JWT_SECRET, "troque-por-um-segredo-longo-e-aleatorio", "curto"])
def test_production_refuses_known_or_short_secret(secret):
    with pytest.raises(ValidationError, match="JWT_SECRET inseguro"):
        Settings(cookie_secure=True, jwt_secret=secret)


def test_production_accepts_strong_secret():
    assert Settings(cookie_secure=True, jwt_secret=STRONG).jwt_secret == STRONG


def test_development_accepts_default_secret():
    # Sem HTTPS (desenvolvimento), o segredo de exemplo continua valendo
    assert Settings(cookie_secure=False, jwt_secret=DEV_JWT_SECRET).jwt_secret == DEV_JWT_SECRET
