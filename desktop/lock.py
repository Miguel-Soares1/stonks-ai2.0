"""
Bloqueio do app por PIN.

Com um PIN definido, a API recusa as rotas de dados (423) até o PIN ser digitado, e volta
a bloquear depois de um tempo sem uso. O estado de desbloqueio vive só na memória: fechar
e abrir o app sempre pede o PIN de novo.

Protege contra quem senta no computador com o app aberto ou abre o app. Não criptografa o
banco: quem tem acesso aos arquivos do usuário no Windows ainda consegue ler os dados.

O PIN é guardado como hash scrypt com sal no config.yaml, nunca em texto. Erros seguidos
aumentam a espera entre tentativas.

Senha do app (ADR 029): com o banco cifrado, o app abre "lacrado" (nenhuma rota de dados
responde, o banco nem é aberto) até a senha ser digitada. A senha abre o banco; o PIN, se
houver, continua bloqueando a tela depois de um tempo sem uso. A mesma espera crescente
vale para PIN e senha.

Windows Hello (ADR 031): opcional, no lugar de digitar o PIN. O PIN continua valendo, para
quando o leitor falhar. O Hello não abre o banco cifrado: aí só a senha serve.
"""

import hashlib
import hmac
import secrets
import logging
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from desktop import hello
from stonks_ai import db_password
from stonks_ai.config import config
from stonks_ai.database import db, encryption_available

logger = logging.getLogger("stonks_ai.desktop")

PIN_MIN, PIN_MAX = 4, 8
DEFAULT_TIMEOUT_MIN = 10
TIMEOUTS_MIN = (0, 5, 10, 30, 60)  # 0 = só bloqueia ao abrir o app
FREE_ATTEMPTS = 3
SCRYPT = {"n": 2**14, "r": 8, "p": 1}

_lock = threading.Lock()
_state = {"unlocked": False, "last_seen": 0.0, "failures": 0, "retry_at": 0.0}
# Rodam uma vez, logo depois de a senha abrir o banco (as tarefas da abertura do app)
_on_open: List[Callable[[], None]] = []


class LockError(Exception):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def _hash(pin: str, salt: bytes) -> str:
    digest = hashlib.scrypt(pin.encode(), salt=salt, **SCRYPT, dklen=32)
    return f"scrypt${salt.hex()}${digest.hex()}"


def _verify(pin: str, stored: str) -> bool:
    try:
        _, salt_hex, _ = stored.split("$")
        return hmac.compare_digest(_hash(pin, bytes.fromhex(salt_hex)), stored)
    except ValueError:
        return False


def _validate_pin(pin: str) -> None:
    if not (pin.isdigit() and PIN_MIN <= len(pin) <= PIN_MAX):
        raise LockError(f"O PIN deve ter de {PIN_MIN} a {PIN_MAX} números.")


def enabled() -> bool:
    return bool(config.get("security", "pin_hash", default=""))


def hello_enabled() -> bool:
    return enabled() and bool(config.get("security", "hello", default=False))


def timeout_minutes() -> int:
    value = config.get("security", "lock_after_minutes", default=DEFAULT_TIMEOUT_MIN)
    return value if value in TIMEOUTS_MIN else DEFAULT_TIMEOUT_MIN


def sealed() -> bool:
    """Banco cifrado e a senha ainda não foi digitada nesta abertura do app."""
    return db.sealed


def is_locked(now: Optional[float] = None) -> bool:
    """Bloqueado = lacrado (falta a senha) ou há PIN e (não foi desbloqueado ou passou o tempo sem uso)."""
    if db.sealed:
        return True
    if not enabled():
        return False
    now = now or time.monotonic()
    with _lock:
        if not _state["unlocked"]:
            return True
        limit = timeout_minutes() * 60
        if limit and now - _state["last_seen"] > limit:
            _state["unlocked"] = False
            return True
        return False


def touch(now: Optional[float] = None) -> None:
    """Registra uso (cada chamada à API) para contar o tempo sem uso."""
    with _lock:
        _state["last_seen"] = now or time.monotonic()


def status() -> Dict[str, Any]:
    retry = max(0.0, _state["retry_at"] - time.monotonic())
    return {
        "enabled": enabled(),
        "hello": hello_enabled(),
        "locked": is_locked(),
        "sealed": db.sealed,
        # Lacrado sem senha definida neste PC: talvez o banco esteja corrompido (a tela explica)
        "password_expected": bool(config.get("security", "db_encrypted", default=False)),
        "encrypted": db.encrypted,
        "encryption_available": encryption_available(),
        "timeout_minutes": timeout_minutes(),
        "retry_after_seconds": round(retry) if retry else 0,
    }


def _check_pin(pin: str, now: float) -> bool:
    """Confere o PIN contando os erros. Chamar com _lock.

    A espera crescente vale para desbloquear e para trocar ou remover o PIN: senão dava
    para chutar o PIN pela troca, sem espera nenhuma.
    """
    return _throttled(lambda: _verify(pin, config.get("security", "pin_hash", default="")), now)


def _throttled(check: Callable[[], bool], now: float) -> bool:
    """Roda a conferência contando os erros; depois de FREE_ATTEMPTS, espera crescente. Chamar com _lock."""
    if now < _state["retry_at"]:
        raise LockError(f"Muitas tentativas. Aguarde {round(_state['retry_at'] - now)} s.", 429)
    if check():
        _state.update(failures=0, retry_at=0.0)
        return True
    _state["failures"] += 1
    extra = _state["failures"] - FREE_ATTEMPTS
    if extra > 0:
        # 5 s, 10 s, 20 s... até 5 minutos
        _state["retry_at"] = now + min(5 * 2 ** (extra - 1), 300)
    return False


def unlock(pin: str, now: Optional[float] = None) -> None:
    now = now or time.monotonic()
    if db.sealed:
        raise LockError("Digite a senha do app.", 423)
    with _lock:
        if _check_pin(pin, now):
            _state.update(unlocked=True, last_seen=now)
            return
    raise LockError("PIN incorreto.", 401)


def _verify_hello(message: str) -> None:
    try:
        hello.verify(message)
    except hello.HelloError as e:
        raise LockError(str(e), 401) from e


def unlock_with_hello() -> None:
    """Desbloqueia a tela com o Windows Hello. Espera a pessoa responder ao diálogo do Windows."""
    if db.sealed:
        raise LockError("Digite a senha do app.", 423)
    if not hello_enabled():
        raise LockError("O Windows Hello não está ligado no app.")
    _verify_hello("Desbloquear o Stonks AI")
    # O diálogo pode ficar aberto por minutos: confere de novo se ainda vale
    if db.sealed or not hello_enabled():
        raise LockError("O Windows Hello foi desligado no app.", 401)
    with _lock:
        _state.update(unlocked=True, last_seen=time.monotonic(), failures=0, retry_at=0.0)


def set_hello(on: bool) -> None:
    """Liga ou desliga o Windows Hello. Ligar exige um PIN (a alternativa) e uma verificação."""
    if on:
        if not enabled():
            raise LockError("Defina um PIN antes: ele é a alternativa se o Windows Hello falhar.")
        _verify_hello("Usar o Windows Hello para desbloquear o Stonks AI")
    config.set(on, "security", "hello")


def lock_now() -> None:
    with _lock:
        _state["unlocked"] = False


def set_pin(new_pin: str, current_pin: str = "", now: Optional[float] = None) -> None:
    """Define, troca (pede o atual) ou remove o PIN (new_pin vazio, pede o atual)."""
    if enabled():
        with _lock:
            ok = _check_pin(current_pin, now or time.monotonic())
        if not ok:
            raise LockError("PIN atual incorreto.", 401)
    if not new_pin:
        config.set("", "security", "pin_hash")
        config.set(False, "security", "hello")  # sem PIN não há o que desbloquear
        return
    _validate_pin(new_pin)
    config.set(_hash(new_pin, secrets.token_bytes(16)), "security", "pin_hash")
    with _lock:
        _state.update(unlocked=True, last_seen=time.monotonic(), failures=0, retry_at=0.0)


def on_open(fn: Callable[[], None]) -> None:
    """Registra uma tarefa para rodar quando a senha abrir o banco."""
    _on_open.append(fn)


def open_database(password: str, now: Optional[float] = None) -> None:
    """Abre o banco cifrado com a senha digitada (também desbloqueia o PIN)."""
    now = now or time.monotonic()
    with _lock:
        if not db.sealed:
            return
        if not _throttled(lambda: db.check_key(password), now):
            raise LockError("Senha incorreta.", 401)
        db.set_key(password)
        _state.update(unlocked=True, last_seen=now)
    for fn in _on_open:
        try:
            fn()
        except Exception as e:  # tarefa da abertura nunca impede de usar o app
            logger.warning("Tarefa da abertura falhou: %s", e)


def set_password(new_password: str, current_password: str = "", now: Optional[float] = None) -> Dict[str, Any]:
    """Define a senha (cifra o banco), troca (pede a atual) ou remove (new vazio, pede a atual)."""
    if not encryption_available():
        raise LockError("A criptografia do banco não está disponível nesta instalação.")
    if db.encrypted:
        with _lock:
            ok = _throttled(lambda: hmac.compare_digest(
                current_password.encode(), (db.key or "").encode()), now or time.monotonic())
        if not ok:
            raise LockError("Senha atual incorreta.", 401)
    elif not new_password:
        raise LockError("O app não tem senha.")
    try:
        return db_password.change_database_key(new_password or None)
    except db_password.PasswordError as e:
        raise LockError(str(e)) from e


def set_timeout(minutes: int) -> None:
    if minutes not in TIMEOUTS_MIN:
        raise LockError("Tempo de bloqueio inválido.")
    config.set(minutes, "security", "lock_after_minutes")


def _reset_for_tests() -> None:
    with _lock:
        _state.update(unlocked=False, last_seen=0.0, failures=0, retry_at=0.0)
