"""Senha do app: banco cifrado com SQLCipher (ADR 029)."""

import sqlite3

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlcipher3")
from fastapi.testclient import TestClient  # noqa: E402

from stonks_ai import backup  # noqa: E402
from stonks_ai.database import db, is_encrypted, open_raw  # noqa: E402
from tests.test_desktop_features import temp_db  # noqa: E402,F401 — fixture reaproveitada
from tests.test_rules_insights_lock import FakeConfig  # noqa: E402

SENHA = "cavalo correto 'bateria'"


@pytest.fixture
def client(temp_db, monkeypatch):  # noqa: F811
    import desktop.api as api
    from desktop import lock
    from stonks_ai import db_password

    fake = FakeConfig()
    monkeypatch.setattr(lock, "config", fake)
    monkeypatch.setattr(db_password, "config", fake)
    lock._reset_for_tests()
    with TestClient(api.app, base_url="http://127.0.0.1") as c:
        yield c
    lock._reset_for_tests()


def _add_tx(client, description="Mercado", amount=100):
    r = client.post("/api/transactions", json={"description": description, "amount": amount, "date": "2026-11-10"})
    assert r.status_code == 201


def _descriptions(client):
    return {t["description"] for t in client.get("/api/transactions?days=0").json()}


def _restart():
    """Como fechar e abrir o app: a senha some da memória."""
    from desktop import lock

    db.set_key(None)
    lock._reset_for_tests()


def test_set_password_encrypts_database_and_backups(client):
    _add_tx(client)
    old = client.post("/api/backups").json()["name"]
    assert not is_encrypted(backup.BACKUP_DIR / old)

    r = client.put("/api/lock/password", json={"new_password": SENHA})
    assert r.status_code == 200, r.text
    # O automático da abertura e o manual
    assert r.json()["encrypted"] is True and r.json()["backups_converted"] == len(backup.list_backups()) == 2

    assert is_encrypted(db.db_path)
    assert db.db_path.read_bytes()[:16] != b"SQLite format 3\x00"
    with pytest.raises(sqlite3.DatabaseError):
        sqlite3.connect(db.db_path).execute("SELECT count(*) FROM transactions").fetchone()
    # O backup antigo, que estava aberto, também foi cifrado
    assert is_encrypted(backup.BACKUP_DIR / old)
    open_raw(backup.BACKUP_DIR / old, SENHA).close()
    # O app continua funcionando, e backups novos saem cifrados
    assert "Mercado" in _descriptions(client)
    new = client.post("/api/backups").json()
    assert new["encrypted"] is True


def test_sealed_until_password(client):
    _add_tx(client, "Farmácia")
    client.put("/api/lock/password", json={"new_password": SENHA})
    _restart()

    st = client.get("/api/lock").json()
    assert st["sealed"] and st["locked"] and st["password_expected"]
    r = client.get("/api/transactions")
    assert r.status_code == 423 and "senha" in r.json()["detail"]
    # Status e boot continuam respondendo (a janela pinta o tema e a tela de senha)
    assert client.get("/api/status").status_code == 200
    assert client.get("/api/boot").json()["lock"]["sealed"] is True
    # O PIN não abre o banco
    assert client.post("/api/lock/unlock", json={"pin": "1234"}).status_code == 423

    assert client.post("/api/lock/open", json={"password": "errada123"}).status_code == 401
    assert client.get("/api/transactions").status_code == 423
    r = client.post("/api/lock/open", json={"password": SENHA})
    assert r.status_code == 200 and r.json()["sealed"] is False
    assert "Farmácia" in _descriptions(client)


def test_open_runs_startup_tasks(client, monkeypatch):
    from desktop import lock

    client.put("/api/lock/password", json={"new_password": SENHA})
    _restart()
    ran = []
    monkeypatch.setattr(lock, "_on_open", [lambda: ran.append(True)])
    client.post("/api/lock/open", json={"password": SENHA})
    assert ran == [True]


def test_wrong_password_backoff(client):
    client.put("/api/lock/password", json={"new_password": SENHA})
    _restart()
    from desktop import lock

    codes = [client.post("/api/lock/open", json={"password": f"errada{i:03}"}).status_code
             for i in range(lock.FREE_ATTEMPTS + 1)]
    assert codes == [401] * (lock.FREE_ATTEMPTS + 1)
    # Agora espera, até com a senha certa
    assert client.post("/api/lock/open", json={"password": SENHA}).status_code == 429


def test_change_and_remove_password(client):
    _add_tx(client, "Padaria")
    client.put("/api/lock/password", json={"new_password": SENHA})
    client.post("/api/backups")

    assert client.put("/api/lock/password", json={"new_password": "outra senha", "current_password": "x"}).status_code == 401
    r = client.put("/api/lock/password", json={"new_password": "outra senha", "current_password": SENHA})
    assert r.status_code == 200 and r.json()["backups_converted"] == len(backup.list_backups())
    assert not db.check_key(SENHA) and db.check_key("outra senha")
    for item in backup.list_backups():
        open_raw(backup.BACKUP_DIR / item["name"], "outra senha").close()

    r = client.put("/api/lock/password", json={"new_password": "", "current_password": "outra senha"})
    assert r.status_code == 200 and r.json()["encrypted"] is False
    assert not is_encrypted(db.db_path)
    assert all(not item["encrypted"] for item in backup.list_backups())
    assert "Padaria" in _descriptions(client)
    _restart()
    assert client.get("/api/lock").json()["sealed"] is False
    assert "Padaria" in _descriptions(client)


def test_password_rules(client):
    assert client.put("/api/lock/password", json={"new_password": "curta"}).status_code == 422
    assert client.put("/api/lock/password", json={"new_password": " " * 10}).status_code == 422
    # Remover sem ter senha
    assert client.put("/api/lock/password", json={"new_password": ""}).status_code == 422
    assert not is_encrypted(db.db_path)


def test_restore_backup_from_another_password(client):
    _add_tx(client, "Antigo")
    client.put("/api/lock/password", json={"new_password": "senha antiga"})
    name = client.post("/api/backups").json()["name"]
    old_bytes = (backup.BACKUP_DIR / name).read_bytes()
    client.put("/api/lock/password", json={"new_password": SENHA, "current_password": "senha antiga"})
    # Volta o backup como estava (com a senha antiga), como se viesse de um pendrive
    (backup.BACKUP_DIR / name).write_bytes(old_bytes)
    _add_tx(client, "Novo")

    r = client.post(f"/api/backups/{name}/restore")
    assert r.status_code == 428
    r = client.post(f"/api/backups/{name}/restore", json={"password": "errada"})
    assert r.status_code == 428 and "incorreta" in r.json()["detail"]
    r = client.post(f"/api/backups/{name}/restore", json={"password": "senha antiga"})
    assert r.status_code == 200, r.text
    # Dados do backup, no formato atual (cifrado com a senha atual)
    assert _descriptions(client) >= {"Antigo"} and "Novo" not in _descriptions(client)
    assert db.check_key(SENHA)


def test_restore_plain_file_into_encrypted_database(client, tmp_path):
    _add_tx(client, "Sem senha")
    plain = client.post("/api/backups").json()["name"]
    content = (backup.BACKUP_DIR / plain).read_bytes()
    client.put("/api/lock/password", json={"new_password": SENHA})
    _add_tx(client, "Depois")

    r = client.post("/api/backups/restore-file", content=content)
    assert r.status_code == 200, r.text
    assert is_encrypted(db.db_path) and db.check_key(SENHA)
    assert "Depois" not in _descriptions(client)


def test_restore_file_with_password_header(client):
    client.put("/api/lock/password", json={"new_password": "senha do pendrive"})
    _add_tx(client, "Do pendrive")
    content = (backup.BACKUP_DIR / client.post("/api/backups").json()["name"]).read_bytes()
    client.put("/api/lock/password", json={"new_password": "", "current_password": "senha do pendrive"})

    assert client.post("/api/backups/restore-file", content=content).status_code == 428
    r = client.post("/api/backups/restore-file", content=content,
                    headers={"X-Backup-Password": "senha%20do%20pendrive"})
    assert r.status_code == 200, r.text
    assert not is_encrypted(db.db_path)
    assert "Do pendrive" in _descriptions(client)


def test_junk_is_not_mistaken_for_encrypted(tmp_path):
    junk = tmp_path / "lixo.db"
    junk.write_bytes(b"lixo")
    assert not is_encrypted(junk)
    junk.write_bytes(b"\x01" * 4096)
    assert is_encrypted(junk)  # páginas inteiras sem cabeçalho: indistinguível de cifrado
    assert not is_encrypted(tmp_path / "nao-existe.db")
