"""
Atualização automática do app instalado (ADR 030).

Ao abrir, o app pergunta ao GitHub qual é o último release publicado. Se houver uma
versão mais nova, baixa o instalador em segundo plano; na próxima vez que o app for
aberto, o instalador roda antes da janela (com a barra de progresso do Inno Setup) e o
app reabre já atualizado. Também dá para instalar na hora, pelo aviso na tela.

Só no executável instalado: rodando pelo código-fonte, quem atualiza é o git.

Cuidados, já que o app vai executar um arquivo baixado da internet:
- só HTTPS e só endereços do GitHub, inclusive depois dos redirecionamentos;
- o nome do arquivo tem de ser StonksAI-Setup-<versão>.exe e a versão maior que a atual
  (nunca volta para uma versão anterior);
- o tamanho e o SHA-256 têm de bater com os que a API do GitHub informa, conferidos ao
  baixar e de novo antes de executar.
O instalador não é assinado (o certificado é pago), então a confiança está na conta do
GitHub que publica os releases.
"""

import hashlib
import json
import logging
import re
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple
from urllib.parse import urlparse

import httpx

from stonks_ai import __version__
from stonks_ai.config import DATA_DIR, config

logger = logging.getLogger("stonks_ai.desktop")

REPO = "Miguel-Soares1/stonks-ai2.0"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET_RE = re.compile(r"^StonksAI-Setup-(\d+)\.(\d+)\.(\d+)\.exe$")
ALLOWED_HOSTS = ("github.com", "api.github.com", "objects.githubusercontent.com",
                 "release-assets.githubusercontent.com")
MAX_BYTES = 400 * 1024 * 1024
UPDATES_DIR = DATA_DIR / "atualizacoes"
PENDING_FILE = "pendente.json"
# Parâmetros do Inno Setup: progresso visível, sem perguntas; /AUTOUPDATE faz o
# instalador reabrir o app no fim (ver [Run] em desktop/installer/stonks-ai.iss)
INSTALLER_ARGS = ["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/AUTOUPDATE"]

_lock = threading.Lock()
_state: Dict[str, Any] = {"status": "idle"}
# app.py registra aqui como fechar o app (o instalador precisa dele fechado)
_quit: Optional[Callable[[], None]] = None


class UpdateError(Exception):
    pass


def supported() -> bool:
    """Só o executável instalado no Windows se atualiza."""
    return bool(getattr(sys, "frozen", False)) and sys.platform == "win32"


def enabled() -> bool:
    return bool(config.get("desktop", "auto_update", default=True))


def set_enabled(value: bool) -> None:
    config.set(bool(value), "desktop", "auto_update")


def parse_version(text: str) -> Optional[Tuple[int, int, int]]:
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", (text or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None  # type: ignore[return-value]


def _check_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS:
        raise UpdateError(f"Endereço de download não permitido: {parsed.hostname}")


def _client(timeout: float, transport: Optional[httpx.BaseTransport] = None) -> httpx.Client:
    """Cliente que recusa, antes de enviar, qualquer requisição fora do GitHub (inclusive redirecionamentos)."""
    return httpx.Client(timeout=timeout, headers={"User-Agent": "StonksAI-updater"}, transport=transport,
                        event_hooks={"request": [lambda req: _check_url(str(req.url))]})


def latest_release(client: Optional[httpx.Client] = None) -> Optional[Dict[str, Any]]:
    """
    O instalador do último release publicado, se for mais novo que esta versão.
    None quando já está na última (ou não há release publicado).
    """
    own = client or _client(15)
    try:
        r = own.get(LATEST_URL, headers={"Accept": "application/vnd.github+json"})
        if r.status_code == 404:
            return None  # nenhum release publicado ainda
        r.raise_for_status()
        release = r.json()
    finally:
        if client is None:
            own.close()
    if release.get("draft") or release.get("prerelease"):
        return None
    current = parse_version(__version__)
    for asset in release.get("assets", []):
        m = ASSET_RE.match(asset.get("name", ""))
        if not m:
            continue
        version = tuple(int(x) for x in m.groups())
        if current is None or version <= current:
            return None
        digest = asset.get("digest") or ""
        if not digest.startswith("sha256:"):
            raise UpdateError("O release não informa o SHA-256 do instalador; atualização recusada.")
        _check_url(asset["browser_download_url"])
        return {
            "version": ".".join(map(str, version)),
            "name": asset["name"],
            "url": asset["browser_download_url"],
            "size": int(asset["size"]),
            "sha256": digest.split(":", 1)[1].lower(),
            "notes": (release.get("body") or "")[:4000],
            "page": release.get("html_url", ""),
        }
    return None


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download(info: Dict[str, Any], client: Optional[httpx.Client] = None) -> Path:
    """Baixa o instalador para DATA_DIR/atualizacoes e o marca como pendente."""
    if info["size"] > MAX_BYTES:
        raise UpdateError("Instalador grande demais.")
    UPDATES_DIR.mkdir(parents=True, exist_ok=True)
    dest = UPDATES_DIR / info["name"]
    part = dest.with_suffix(".part")
    own = client or _client(60)
    try:
        _check_url(info["url"])
        with own.stream("GET", info["url"], follow_redirects=True) as r:
            # Cada redirecionamento também tem de ser do GitHub
            for hop in [*r.history, r]:
                _check_url(str(hop.url))
            r.raise_for_status()
            h = hashlib.sha256()
            size = 0
            with open(part, "wb") as f:
                for chunk in r.iter_bytes(1024 * 1024):
                    size += len(chunk)
                    if size > info["size"]:
                        raise UpdateError("O download veio maior que o informado.")
                    h.update(chunk)
                    f.write(chunk)
        if size != info["size"] or h.hexdigest() != info["sha256"]:
            raise UpdateError("O instalador baixado não confere com o do GitHub (tamanho ou SHA-256).")
        part.replace(dest)
    except Exception:
        part.unlink(missing_ok=True)
        raise
    finally:
        if client is None:
            own.close()
    pending = {k: info[k] for k in ("version", "name", "sha256", "notes", "page")}
    (UPDATES_DIR / PENDING_FILE).write_text(json.dumps(pending, ensure_ascii=False), encoding="utf-8")
    return dest


def pending_installer() -> Optional[Dict[str, Any]]:
    """Instalador já baixado e conferido de uma versão mais nova que esta; senão None (e limpa a pasta)."""
    marker = UPDATES_DIR / PENDING_FILE
    try:
        info = json.loads(marker.read_text(encoding="utf-8"))
        path = UPDATES_DIR / info["name"]
        version = parse_version(info["version"])
        current = parse_version(__version__)
        if (ASSET_RE.match(info["name"]) and path.is_file() and version and current
                and version > current and _sha256(path) == info["sha256"]):
            return {**info, "path": path}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    clean()
    return None


def clean() -> None:
    """Apaga instaladores antigos (depois de atualizar, ou um download que não confere)."""
    if UPDATES_DIR.exists():
        for f in UPDATES_DIR.iterdir():
            if f.is_file() and f.suffix != ".part":  # .part: download em andamento
                f.unlink(missing_ok=True)


def run_installer(info: Dict[str, Any]) -> None:
    """Inicia o instalador sem esperar por ele (o app tem de fechar logo em seguida)."""
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen([str(info["path"]), *INSTALLER_ARGS], creationflags=flags, close_fds=True)  # noqa: S603


# ── Estado para a tela ──────────────────────────────────────────────────

def status() -> Dict[str, Any]:
    with _lock:
        return {**_state, "current": __version__, "supported": supported(), "enabled": enabled()}


def _set(**kw: Any) -> None:
    with _lock:
        _state.clear()
        _state.update(kw)


def check_and_download() -> None:
    """Procura uma versão nova e baixa o instalador. Sem internet, fica quieto."""
    if not supported():
        _set(status="unsupported")
        return
    _set(status="checking")
    try:
        ready = pending_installer()
        if ready:
            _set(status="ready", version=ready["version"], notes=ready.get("notes", ""))
            return
        info = latest_release()
        if not info:
            _set(status="up_to_date")
            return
        _set(status="downloading", version=info["version"])
        download(info)
        _set(status="ready", version=info["version"], notes=info["notes"])
    except Exception as e:  # sem internet, GitHub fora do ar: tenta na próxima abertura
        logger.warning("Atualização automática falhou: %s", e)
        _set(status="error", error=str(e))


def start_background_check() -> None:
    threading.Thread(target=check_and_download, daemon=True, name="updater").start()


def on_quit(fn: Callable[[], None]) -> None:
    global _quit
    _quit = fn


def install_now() -> None:
    """Pedido pela tela: roda o instalador já baixado e fecha o app."""
    info = pending_installer()
    if not info:
        raise UpdateError("Nenhuma atualização baixada.")
    run_installer(info)
    if _quit:
        _quit()
