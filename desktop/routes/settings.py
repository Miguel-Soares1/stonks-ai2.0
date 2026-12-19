"""Rotas de ajustes: modelo de IA (Ollama), bolsa padrão, backup e informações do sistema."""

import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional
from urllib.parse import unquote

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from desktop import autostart, hello, lock, updater
from desktop.state import financial_agent, reset_agents
from stonks_ai import __version__, backup
from stonks_ai.config import DATA_DIR, config
from stonks_ai.database import db

router = APIRouter(prefix="/api")

class SettingsIn(BaseModel):
    model: str = Field(min_length=1, max_length=200)
    temperature: float = Field(ge=0, le=2)
    endpoint: str = Field(min_length=1, max_length=500)
    default_exchange: Literal["B3", "NYSE"] = "B3"


@router.get("/status")
def status() -> Dict[str, Any]:
    """Estado do sistema: a IA local está no ar? E onde os dados ficam."""
    return {
        "llm": {
            "available": financial_agent().check_llm_available(),
            "provider": "ollama",
            "model": config.get("llm", "model", default=""),
        },
        "data_dir": str(DATA_DIR),
        "theme": config.get("ui", "theme", default="system"),
    }


@router.get("/boot")
def boot() -> Dict[str, Any]:
    """O mínimo para a primeira pintura da janela (rápido e liberado com o app bloqueado)."""
    return {
        "theme": config.get("ui", "theme", default="system"),
        "hide_values": bool(config.get("ui", "hide_values", default=False)),
        "lock": lock.status(),
    }


class ThemeIn(BaseModel):
    theme: Literal["light", "dark", "system"]


@router.put("/settings/theme")
def save_theme(body: ThemeIn) -> Dict[str, str]:
    config.set(body.theme, "ui", "theme")
    return {"theme": body.theme}


class HideValuesIn(BaseModel):
    hide_values: bool


@router.put("/settings/hide-values")
def save_hide_values(body: HideValuesIn) -> Dict[str, bool]:
    """Ocultar valores (R$ ••••) para usar o app perto de outras pessoas."""
    config.set(body.hide_values, "ui", "hide_values")
    return {"hide_values": body.hide_values}


class BackgroundIn(BaseModel):
    close_to_tray: bool
    start_with_windows: bool


def _background() -> Dict[str, bool]:
    return {
        "close_to_tray": bool(config.get("desktop", "close_to_tray", default=True)),
        "start_with_windows": autostart.is_enabled(),
        "autostart_supported": autostart.supported(),
    }


@router.get("/settings/background")
def background() -> Dict[str, bool]:
    """Fechar a janela deixa o app na bandeja? Abrir com o Windows?"""
    return _background()


@router.put("/settings/background")
def save_background(body: BackgroundIn) -> Dict[str, bool]:
    config.set(body.close_to_tray, "desktop", "close_to_tray")
    if autostart.supported():
        autostart.set_enabled(body.start_with_windows)
    elif body.start_with_windows:
        raise HTTPException(status_code=422, detail="Abrir com o Windows só funciona no app instalado.")
    return _background()


@router.get("/settings")
def settings() -> Dict[str, Any]:
    llm = config.get("llm", default={}) or {}
    return {
        "model": llm.get("model", ""),
        "temperature": llm.get("temperature", 0.3),
        "endpoint": llm.get("endpoint", "http://localhost:11434"),
        "default_exchange": config.get("stocks", "default_exchange", default="B3"),
        "system": {
            "version": __version__,
            "data_dir": str(DATA_DIR),
            "database": str(db.db_path),
            "database_ok": db.health_check(),
        },
    }


@router.put("/settings")
def save_settings(body: SettingsIn) -> Dict[str, Any]:
    config.set(body.model.strip(), "llm", "model")
    config.set(body.temperature, "llm", "temperature")
    config.set(body.endpoint.strip(), "llm", "endpoint")
    config.set(body.default_exchange, "stocks", "default_exchange")
    # Os agentes guardam o cliente LLM; recria para valer o novo modelo
    reset_agents()
    return settings()


# ── Bloqueio por PIN ────────────────────────────────────────────────────

class UnlockIn(BaseModel):
    pin: str = Field(max_length=32)


class PinIn(BaseModel):
    new_pin: str = Field(default="", max_length=32)  # vazio remove o PIN
    current_pin: str = Field(default="", max_length=32)


class HelloIn(BaseModel):
    enabled: bool


class LockTimeoutIn(BaseModel):
    minutes: int


def _lock_call(fn, *args) -> Dict[str, Any]:
    try:
        fn(*args)
    except lock.LockError as e:
        raise HTTPException(status_code=e.status, detail=str(e))
    return lock.status()


@router.get("/lock")
def lock_status() -> Dict[str, Any]:
    return lock.status()


@router.post("/lock/unlock")
def lock_unlock(body: UnlockIn) -> Dict[str, Any]:
    return _lock_call(lock.unlock, body.pin)


@router.post("/lock/unlock-hello")
def lock_unlock_hello() -> Dict[str, Any]:
    """Abre o diálogo do Windows Hello e só responde quando a pessoa termina."""
    return _lock_call(lock.unlock_with_hello)


@router.get("/lock/hello")
def lock_hello() -> Dict[str, Any]:
    """O Windows Hello pode ser usado neste computador? Se não, por quê."""
    reason = hello.unavailable_reason()
    return {"available": not reason, "reason": reason}


@router.put("/lock/hello")
def lock_set_hello(body: HelloIn) -> Dict[str, Any]:
    return _lock_call(lock.set_hello, body.enabled)


@router.post("/lock/lock")
def lock_lock() -> Dict[str, Any]:
    return _lock_call(lock.lock_now)


@router.put("/lock/pin")
def lock_set_pin(body: PinIn) -> Dict[str, Any]:
    return _lock_call(lock.set_pin, body.new_pin, body.current_pin)


@router.put("/lock/timeout")
def lock_set_timeout(body: LockTimeoutIn) -> Dict[str, Any]:
    return _lock_call(lock.set_timeout, body.minutes)


# ── Senha do app (banco cifrado, ADR 029) ───────────────────────────────

class OpenIn(BaseModel):
    password: str = Field(max_length=256)


class PasswordIn(BaseModel):
    new_password: str = Field(default="", max_length=256)  # vazio remove a senha
    current_password: str = Field(default="", max_length=256)


@router.post("/lock/open")
def lock_open(body: OpenIn) -> Dict[str, Any]:
    """Abre o banco cifrado com a senha (liberada com o app lacrado)."""
    return _lock_call(lock.open_database, body.password)


@router.put("/lock/password")
def lock_set_password(body: PasswordIn) -> Dict[str, Any]:
    """Define a senha (cifra o banco e os backups), troca ou remove."""
    try:
        result = lock.set_password(body.new_password, body.current_password)
    except lock.LockError as e:
        raise HTTPException(status_code=e.status, detail=str(e))
    reset_agents()
    return {**lock.status(), **result}


# ── Atualização automática (ADR 030) ───────────────────────────────────

class AutoUpdateIn(BaseModel):
    enabled: bool


@router.get("/update")
def update_status() -> Dict[str, Any]:
    """Estado da atualização: procurando, baixando, pronta para instalar, em dia..."""
    return updater.status()


@router.post("/update/check")
def update_check() -> Dict[str, Any]:
    if not updater.supported():
        raise HTTPException(status_code=422, detail="A atualização automática só funciona no app instalado.")
    if updater.status()["status"] not in ("checking", "downloading"):
        updater.start_background_check()
    return updater.status()


@router.post("/update/install", status_code=202)
def update_install() -> Dict[str, Any]:
    """Instala a versão já baixada: o app fecha e reabre atualizado."""
    try:
        updater.install_now()
    except updater.UpdateError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return updater.status()


@router.put("/settings/auto-update")
def save_auto_update(body: AutoUpdateIn) -> Dict[str, Any]:
    updater.set_enabled(body.enabled)
    return updater.status()


# ── Backup ──────────────────────────────────────────────────────────────

MAX_RESTORE_BYTES = 500 * 1024 * 1024
# 428: o backup é cifrado com outra senha; a tela pede a senha dele e manda de novo
NEEDS_PASSWORD = 428


def _backup_error(e: "backup.BackupError") -> HTTPException:
    return HTTPException(status_code=NEEDS_PASSWORD if e.needs_password else 422, detail=str(e))


class RestoreIn(BaseModel):
    password: Optional[str] = Field(default=None, max_length=256)


@router.get("/backups")
def backups() -> Dict[str, Any]:
    return {"folder": str(backup.BACKUP_DIR), "items": backup.list_backups()}


@router.post("/backups", status_code=201)
def backup_create() -> Dict[str, Any]:
    try:
        return backup.create_backup()
    except backup.BackupError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/backups/{name}/restore")
def backup_restore(name: str, body: Optional[RestoreIn] = None) -> Dict[str, Any]:
    try:
        result = backup.restore_backup(backup.backup_path(name), body.password if body else None)
    except backup.BackupError as e:
        raise _backup_error(e)
    reset_agents()
    return result


@router.post("/backups/restore-file")
async def backup_restore_file(request: Request) -> Dict[str, Any]:
    """Restaura a partir de um arquivo .db escolhido pelo usuário (o corpo é o arquivo).

    A senha de um backup cifrado vem no cabeçalho X-Backup-Password (codificada como URL,
    porque cabeçalho só aceita texto simples).
    """
    password = unquote(request.headers.get("x-backup-password", "")) or None
    content = await request.body()
    if not content:
        raise HTTPException(status_code=422, detail="O arquivo está vazio.")
    if len(content) > MAX_RESTORE_BYTES:
        raise HTTPException(status_code=413, detail="Arquivo maior que 500 MB.")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "restaurar.db"
        path.write_bytes(content)
        try:
            result = backup.restore_backup(path, password)
        except backup.BackupError as e:
            raise _backup_error(e)
    reset_agents()
    return result


@router.post("/backups/open-folder", status_code=204)
def backup_open_folder() -> None:
    """Abre a pasta dos backups no Explorer, para copiar para um pendrive ou nuvem."""
    backup.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(backup.BACKUP_DIR)  # noqa: S606 — caminho fixo, não vem do usuário
    else:
        raise HTTPException(status_code=501, detail="Disponível só no Windows.")


@router.get("/settings/ollama-models")
def ollama_models() -> List[Dict[str, Any]]:
    """Modelos instalados no Ollama, com o tamanho em disco."""
    endpoint = config.get("llm", "endpoint", default="http://localhost:11434").rstrip("/")
    try:
        models = httpx.get(f"{endpoint}/api/tags", timeout=5).json().get("models", [])
    except Exception:
        return []
    return [
        {"name": m.get("name"), "size_gb": round(m.get("size", 0) / 1024**3, 2)}
        for m in sorted(models, key=lambda m: m.get("size", 0))
    ]
