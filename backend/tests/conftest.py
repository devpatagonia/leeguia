import http.client
from pathlib import Path
import socket
from typing import Any

from alembic import command
from alembic.config import Config as AlembicConfig
import httpx
import psycopg
from psycopg import sql
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.db import get_db
from app.main import app

try:
    import httpx2
except ImportError:
    httpx2 = None  # type: ignore[assignment]

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_DB_NAME = "leeguia_test"
TEST_DATABASE_URL = (
    f"postgresql+psycopg://leeguia:leeguia_dev@localhost:5433/{TEST_DB_NAME}"
)

VARS_ENTORNO_APP: tuple[str, ...] = (
    "DATABASE_URL",
    "JWT_SECRET",
    "JWT_EXP_MINUTOS",
    "SEED_EMAIL",
    "SEED_PASSWORD",
    "CORS_ORIGINS",
    "PROVEEDOR_IA",
    "PROVEEDOR_IA_RESPALDO",
    "GEMINI_API_KEY",
    "GEMINI_MODEL",
    "GEMINI_MODEL_RESPALDO",
    "GEMINI_TIMEOUT_S",
    "GOOGLE_API_KEY",
    "OPENROUTER_API_KEY",
    "OPENROUTER_MODEL",
    "OPENROUTER_BASE_URL",
    "USD_CLP",
    "API_HOST",
    "API_PORT",
    "UPLOAD_DIR",
    "UMBRAL_CONFIANZA",
)


@pytest.fixture(autouse=True)
def aislar_configuracion(monkeypatch: pytest.MonkeyPatch):
    """Evita que las pruebas lean el archivo .env real o variables del entorno local."""
    for var in VARS_ENTORNO_APP:
        monkeypatch.delenv(var, raising=False)

    monkeypatch.setitem(Settings.model_config, "env_file", None)
    get_settings.cache_clear()
    try:
        yield
    finally:
        get_settings.cache_clear()


@pytest.fixture(autouse=True)
def bloquear_red_en_pruebas(monkeypatch: pytest.MonkeyPatch):
    """Bloquea llamadas HTTP reales (httpx/httpx2/http.client) y sockets externos."""

    def _bloquear_http(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError(
            "Red bloqueada en pruebas: no se permiten llamadas HTTP reales a internet."
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", _bloquear_http)
    monkeypatch.setattr(
        httpx.AsyncHTTPTransport, "handle_async_request", _bloquear_http
    )

    if httpx2 is not None:
        monkeypatch.setattr(httpx2.HTTPTransport, "handle_request", _bloquear_http)
        monkeypatch.setattr(
            httpx2.AsyncHTTPTransport, "handle_async_request", _bloquear_http
        )

    monkeypatch.setattr(http.client.HTTPConnection, "connect", _bloquear_http)
    monkeypatch.setattr(http.client.HTTPSConnection, "connect", _bloquear_http)

    socket_connect_original = socket.socket.connect
    socket_connect_ex_original = socket.socket.connect_ex

    def _es_loopback(direccion: Any) -> bool:
        if isinstance(direccion, tuple) and direccion:
            host = str(direccion[0])
            return host in ("127.0.0.1", "::1")
        return False

    def _socket_connect_seguro(self: socket.socket, direccion: Any) -> Any:
        if not _es_loopback(direccion):
            raise RuntimeError(
                f"Red bloqueada en pruebas: intento de conexion socket real a {direccion}."
            )
        return socket_connect_original(self, direccion)

    def _socket_connect_ex_seguro(self: socket.socket, direccion: Any) -> Any:
        if not _es_loopback(direccion):
            raise RuntimeError(
                f"Red bloqueada en pruebas: intento de conexion socket real a {direccion}."
            )
        return socket_connect_ex_original(self, direccion)

    def _bloquear_create_connection(direccion: Any, *args: Any, **kwargs: Any) -> Any:
        raise RuntimeError(
            f"Red bloqueada en pruebas: intento de conexion real a {direccion}."
        )

    monkeypatch.setattr(socket.socket, "connect", _socket_connect_seguro)
    monkeypatch.setattr(socket.socket, "connect_ex", _socket_connect_ex_seguro)
    monkeypatch.setattr(socket, "create_connection", _bloquear_create_connection)


def _asegurar_base_datos_test(url_test: str) -> None:
    """Crea la base de datos leeguia_test en el contenedor Postgres si no existe."""
    parsed = make_url(url_test)
    assert parsed.database == TEST_DB_NAME, (
        f"Las pruebas solo pueden usar '{TEST_DB_NAME}', nunca '{parsed.database}'."
    )

    url_admin = parsed.set(drivername="postgresql", database="postgres").render_as_string(
        hide_password=False
    )
    with psycopg.connect(url_admin, autocommit=True, connect_timeout=5) as conn:
        existe = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s",
            (TEST_DB_NAME,),
        ).fetchone()
        if not existe:
            conn.execute(
                sql.SQL("CREATE DATABASE {}").format(sql.Identifier(TEST_DB_NAME))
            )


@pytest.fixture(scope="session")
def db_test_engine():
    """Engine SQLAlchemy conectado exclusivamente a leeguia_test con migraciones Alembic."""
    _asegurar_base_datos_test(TEST_DATABASE_URL)

    # Aplicar migraciones reales de Alembic sobre leeguia_test sin tocar leeguia
    prev_env_file = Settings.model_config.get("env_file")
    Settings.model_config["env_file"] = None
    get_settings.cache_clear()
    import os

    prev_db_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL
    try:
        alembic_cfg = AlembicConfig(str(BACKEND_DIR / "alembic.ini"))
        alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        alembic_cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
        command.upgrade(alembic_cfg, "head")
    finally:
        if prev_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev_db_url
        Settings.model_config["env_file"] = prev_env_file
        get_settings.cache_clear()

    engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_session(
    db_test_engine,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
):
    """Sesion limpia sobre leeguia_test con uploads aislado en tmp_path."""
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("JWT_SECRET", "secreto-jwt-solo-pruebas-leeguia-2026")
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("PROVEEDOR_IA", "openrouter")
    monkeypatch.setenv("PROVEEDOR_IA_RESPALDO", "")
    monkeypatch.setenv("USD_CLP", "950")
    get_settings.cache_clear()

    SessionTesting = sessionmaker(
        bind=db_test_engine,
        autocommit=False,
        autoflush=False,
        class_=Session,
    )

    with db_test_engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE correcciones, items, campos, documentos, usuarios "
                "RESTART IDENTITY CASCADE"
            )
        )

    def _override_get_db():
        db = SessionTesting()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    session = SessionTesting()
    try:
        yield session
    finally:
        session.close()
        app.dependency_overrides.pop(get_db, None)
        get_settings.cache_clear()
