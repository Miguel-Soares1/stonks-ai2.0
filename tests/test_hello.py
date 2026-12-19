"""Windows Hello no desbloqueio (ADR 031). O diálogo do Windows é sempre simulado aqui."""

import sys
import threading

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from desktop import hello  # noqa: E402
from stonks_ai.database import db  # noqa: E402
from tests.test_desktop_features import temp_db  # noqa: E402,F401 — fixture reaproveitada
from tests.test_rules_insights_lock import lock  # noqa: E402,F401 — fixture reaproveitada


class FakeWindows:
    """O Windows Hello de mentira: disponibilidade e resposta do diálogo."""

    def __init__(self):
        self.availability = hello.AVAILABLE
        self.result = hello.VERIFIED
        self.prompts = []

    def request(self, hwnd, message):
        self.prompts.append((hwnd, message))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.fixture
def windows(monkeypatch):
    fake = FakeWindows()
    monkeypatch.setattr(hello.sys, "platform", "win32")
    monkeypatch.setattr(hello, "_window", lambda: 42)
    monkeypatch.setattr(hello, "_availability", lambda: fake.availability)
    monkeypatch.setattr(hello, "_request", fake.request)
    return fake


@pytest.fixture
def client(temp_db, lock, windows):  # noqa: F811
    import desktop.api as api

    with TestClient(api.app, base_url="http://127.0.0.1") as c:
        yield c


def _enable(client):
    assert client.put("/api/lock/pin", json={"new_pin": "1234"}).status_code == 200
    r = client.put("/api/lock/hello", json={"enabled": True})
    assert r.status_code == 200, r.text
    return r.json()


def test_unlocks_with_hello(client, windows):
    assert _enable(client)["hello"] is True
    client.post("/api/lock/lock")
    assert client.get("/api/transactions").status_code == 423
    r = client.post("/api/lock/unlock-hello")
    assert r.status_code == 200 and r.json()["locked"] is False
    assert client.get("/api/transactions").status_code == 200
    # Um diálogo ao ligar e outro ao desbloquear, presos à janela do app
    assert [hwnd for hwnd, _ in windows.prompts] == [42, 42]


@pytest.mark.parametrize("result", [1, 2, 3, 4, 5, 6, 99, OSError("quebrou")])
def test_anything_but_verified_keeps_locked(client, windows, result):
    _enable(client)
    client.post("/api/lock/lock")
    windows.result = result
    r = client.post("/api/lock/unlock-hello")
    assert r.status_code == 401 and r.json()["detail"]
    assert client.get("/api/transactions").status_code == 423
    # O PIN continua valendo
    assert client.post("/api/lock/unlock", json={"pin": "1234"}).status_code == 200


def test_needs_a_pin_and_a_verified_person_to_turn_on(client, windows):
    r = client.put("/api/lock/hello", json={"enabled": True})
    assert r.status_code == 422 and "PIN" in r.json()["detail"]
    assert windows.prompts == []
    client.put("/api/lock/pin", json={"new_pin": "1234"})
    windows.result = 6
    assert client.put("/api/lock/hello", json={"enabled": True}).status_code == 401
    assert client.get("/api/lock").json()["hello"] is False


def test_cannot_turn_on_while_locked(client, windows):
    client.put("/api/lock/pin", json={"new_pin": "1234"})
    client.post("/api/lock/lock")
    assert client.put("/api/lock/hello", json={"enabled": True}).status_code == 423
    # Desligado, a rota livre não desbloqueia nem abre o diálogo
    assert client.post("/api/lock/unlock-hello").status_code == 422
    assert windows.prompts == [] and client.get("/api/lock").json()["locked"] is True


def test_removing_the_pin_turns_hello_off(client):
    _enable(client)
    client.put("/api/lock/pin", json={"new_pin": "", "current_pin": "1234"})
    st = client.put("/api/lock/pin", json={"new_pin": "5678"}).json()
    assert st["enabled"] is True and st["hello"] is False


def test_turning_off_does_not_prompt(client, windows):
    _enable(client)
    windows.prompts.clear()
    assert client.put("/api/lock/hello", json={"enabled": False}).json()["hello"] is False
    assert windows.prompts == []


def test_hello_never_replaces_the_password(client, windows, monkeypatch):
    """Com o banco cifrado e lacrado, só a senha abre: o Hello não conhece a senha."""
    _enable(client)
    windows.prompts.clear()
    monkeypatch.setattr(type(db), "sealed", property(lambda self: True))
    assert client.post("/api/lock/unlock-hello").status_code == 423
    assert windows.prompts == []


def test_hello_works_during_the_pin_wait(client, lock):  # noqa: F811
    """A espera é contra chute de PIN; o Windows tem o próprio limite de tentativas."""
    _enable(client)
    client.post("/api/lock/lock")
    for _ in range(lock.FREE_ATTEMPTS + 1):
        client.post("/api/lock/unlock", json={"pin": "0000"})
    assert client.post("/api/lock/unlock", json={"pin": "1234"}).status_code == 429
    assert client.post("/api/lock/unlock-hello").status_code == 200


def test_turned_off_while_the_dialog_was_open(lock, windows, monkeypatch):  # noqa: F811
    lock.set_pin("1234")
    lock.set_hello(True)
    lock.lock_now()

    def turn_off_then_verify(hwnd, message):
        lock.config.set(False, "security", "hello")
        return hello.VERIFIED

    monkeypatch.setattr(hello, "_request", turn_off_then_verify)
    with pytest.raises(lock.LockError):
        lock.unlock_with_hello()
    assert lock.is_locked()


def test_one_dialog_at_a_time(windows, monkeypatch):
    opened, release = threading.Event(), threading.Event()

    def slow(hwnd, message):
        opened.set()
        release.wait(5)
        return hello.VERIFIED

    monkeypatch.setattr(hello, "_request", slow)
    first = threading.Thread(target=hello.verify, args=("a",))
    first.start()
    try:
        assert opened.wait(5)
        with pytest.raises(hello.HelloError, match="já está aberto"):
            hello.verify("b")
    finally:
        release.set()
        first.join()
    hello.verify("c")  # liberado depois que o primeiro fecha


def test_availability_route(client, windows):
    assert client.get("/api/lock/hello").json() == {"available": True, "reason": ""}
    windows.availability = 2
    r = client.get("/api/lock/hello").json()
    assert r["available"] is False and "Opções de entrada" in r["reason"]


def test_no_window_means_no_hello(monkeypatch):
    monkeypatch.setattr(hello, "_window", None)
    assert "janela do app" in hello.unavailable_reason()


@pytest.mark.skipif(sys.platform != "win32", reason="Só no Windows")
def test_real_windows_answers_without_a_dialog():
    """Chama o WinRT de verdade (sem abrir o diálogo): IIDs e tabela de métodos certos."""
    assert hello._availability() in range(5)
    with hello._factory(hello._IID_INTEROP) as interop:
        assert interop.value
