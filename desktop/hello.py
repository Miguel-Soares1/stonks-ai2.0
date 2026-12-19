"""
Windows Hello (rosto, digital ou PIN do Windows) para desbloquear a tela do app (ADR 031).

Quem confere a pessoa é o Windows: o app só recebe "verificado" ou o motivo de não ter sido.
Nenhum dado biométrico passa por aqui.

A API é a UserConsentVerifier do WinRT, chamada direto pelo ctypes, sem dependência nova.
A versão "ForWindow" prende o diálogo à janela do app; sem isso ele pode abrir atrás dela.
"""

import ctypes
import logging
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from typing import Callable, Iterator, Optional

logger = logging.getLogger("stonks_ai.desktop")

_CLASS = "Windows.Security.Credentials.UI.UserConsentVerifier"
_IID_STATICS = "af4f3f91-564c-4ddc-b8b5-973447627c65"
_IID_INTEROP = "39e050c3-4e74-441a-8dc0-b81104df949c"
_IID_ASYNC_INFO = "00000036-0000-0000-c000-000000000046"
# IAsyncOperation<UserConsentVerificationResult>
_IID_ASYNC_RESULT = "fd596ffd-2318-558f-9dbe-d21df43764a5"

# Posição dos métodos na tabela de cada interface (0 a 5 são de IUnknown e IInspectable)
_QUERY_INTERFACE, _RELEASE = 0, 2
_CHECK_AVAILABILITY = 6  # IUserConsentVerifierStatics
_REQUEST_FOR_WINDOW = 6  # IUserConsentVerifierInterop
_GET_RESULTS = 8         # IAsyncOperation<T>
_GET_STATUS = 7          # IAsyncInfo

_STARTED, _COMPLETED = 0, 1
_POLL_SECONDS = 0.05

AVAILABLE = 0
_UNAVAILABLE = {
    1: "Este computador não tem o Windows Hello.",
    2: "Configure o Windows Hello em Configurações do Windows → Contas → Opções de entrada.",
    3: "O Windows Hello está desativado por uma regra deste computador.",
    4: "O leitor do Windows Hello está ocupado. Tente de novo.",
}
VERIFIED = 0
_REFUSED = {
    **_UNAVAILABLE,
    5: "Muitas tentativas no Windows Hello. Use o PIN do app.",
    6: "Verificação cancelada. Tente de novo ou use o PIN do app.",
}
_FAILED = "O Windows Hello não respondeu. Use o PIN do app."


class HelloError(Exception):
    pass


_window: Optional[Callable[[], int]] = None
_prompt = threading.Lock()  # um diálogo por vez


def set_window(handle: Optional[Callable[[], int]]) -> None:
    """O app informa como obter o HWND da janela. Sem janela (API sozinha, testes), não há Hello."""
    global _window
    _window = handle


# ── WinRT pelo ctypes ───────────────────────────────────────────────────

def _guid(text: str):
    return (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


def _check(hresult: int) -> None:
    if hresult < 0:
        raise OSError(f"WinRT 0x{hresult & 0xFFFFFFFF:08X}")


def _call(obj: ctypes.c_void_p, slot: int, *args, types=()) -> int:
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    method = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *types)(table[slot])
    return method(obj, *args)


@contextmanager
def _owned(obj: ctypes.c_void_p) -> Iterator[ctypes.c_void_p]:
    try:
        yield obj
    finally:
        if obj.value:
            _call(obj, _RELEASE)


@contextmanager
def _hstring(text: str) -> Iterator[ctypes.c_void_p]:
    combase = ctypes.windll.combase
    combase.WindowsDeleteString.argtypes = [ctypes.c_void_p]
    handle = ctypes.c_void_p()
    size = len(text.encode("utf-16-le")) // 2
    _check(combase.WindowsCreateString(ctypes.c_wchar_p(text), ctypes.c_uint32(size), ctypes.byref(handle)))
    try:
        yield handle
    finally:
        combase.WindowsDeleteString(handle)


@contextmanager
def _factory(iid: str) -> Iterator[ctypes.c_void_p]:
    """A classe UserConsentVerifier, pela interface pedida, com o COM iniciado nesta thread."""
    combase = ctypes.windll.combase
    # Falha só se a thread já usa outro modo do COM, o que também serve
    started = combase.RoInitialize(1) >= 0
    try:
        factory = ctypes.c_void_p()
        with _hstring(_CLASS) as name:
            _check(combase.RoGetActivationFactory(name, _guid(iid), ctypes.byref(factory)))
        with _owned(factory):
            yield factory
    finally:
        if started:
            combase.RoUninitialize()


def _wait(operation: ctypes.c_void_p) -> int:
    """Espera a operação terminar e devolve o resultado (um enum)."""
    info = ctypes.c_void_p()
    _check(_call(operation, _QUERY_INTERFACE, _guid(_IID_ASYNC_INFO), ctypes.byref(info),
                 types=(ctypes.c_void_p, ctypes.c_void_p)))
    value = ctypes.c_int(_STARTED)
    with _owned(info):
        while True:
            _check(_call(info, _GET_STATUS, ctypes.byref(value), types=(ctypes.c_void_p,)))
            if value.value != _STARTED:
                break
            time.sleep(_POLL_SECONDS)
    if value.value != _COMPLETED:
        raise OSError(f"operação terminou com o estado {value.value}")
    _check(_call(operation, _GET_RESULTS, ctypes.byref(value), types=(ctypes.c_void_p,)))
    return value.value


def _availability() -> int:
    operation = ctypes.c_void_p()
    with _factory(_IID_STATICS) as statics:
        _check(_call(statics, _CHECK_AVAILABILITY, ctypes.byref(operation), types=(ctypes.c_void_p,)))
        with _owned(operation):
            return _wait(operation)


def _request(hwnd: int, message: str) -> int:
    operation = ctypes.c_void_p()
    with _factory(_IID_INTEROP) as interop, _hstring(message) as text:
        _check(_call(interop, _REQUEST_FOR_WINDOW, hwnd, text, _guid(_IID_ASYNC_RESULT), ctypes.byref(operation),
                     types=(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)))
        with _owned(operation):
            return _wait(operation)


# ── Usado pelo bloqueio ─────────────────────────────────────────────────

def unavailable_reason() -> str:
    """Vazio se o Windows Hello pode ser usado agora; senão, o motivo para mostrar na tela."""
    if sys.platform != "win32" or _window is None:
        return "O Windows Hello só funciona na janela do app, no Windows."
    try:
        code = _availability()
    except (OSError, AttributeError) as e:
        logger.warning("Não foi possível consultar o Windows Hello: %s", e)
        return _UNAVAILABLE[1]
    return "" if code == AVAILABLE else _UNAVAILABLE.get(code, _UNAVAILABLE[1])


def verify(message: str) -> None:
    """Abre o diálogo do Windows Hello e espera. HelloError se a pessoa não foi verificada."""
    if not _prompt.acquire(blocking=False):
        raise HelloError("O Windows Hello já está aberto.")
    try:
        reason = unavailable_reason()
        if reason:
            raise HelloError(reason)
        try:
            code = _request(_window(), message)
        except Exception as e:
            logger.warning("Windows Hello falhou: %s", e)
            raise HelloError(_FAILED) from e
        if code != VERIFIED:
            raise HelloError(_REFUSED.get(code, _FAILED))
    finally:
        _prompt.release()
