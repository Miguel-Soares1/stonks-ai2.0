"""
Senha do banco (ADR 029): cifrar, trocar a senha e remover a criptografia.

O banco é copiado para um arquivo novo no formato desejado (sqlcipher_export), a cópia é
conferida (integridade e número de linhas de cada tabela) e só então toma o lugar do
original. Os backups da pasta de backups que abrem com a senha antiga são convertidos
também: senão um backup antigo sem senha deixaria os dados expostos, e um com a senha
antiga não abriria mais sem ela.

A senha nunca é gravada: o SQLCipher deriva a chave dela (PBKDF2-HMAC-SHA512 com 256 mil
iterações e o sal guardado no próprio arquivo). Esquecer a senha = perder os dados.
"""

import logging
import os
import time
from pathlib import Path
from typing import Any, Dict, Optional

from stonks_ai import backup
from stonks_ai.config import config
from stonks_ai.database import db, export_copy, is_encrypted, open_raw

logger = logging.getLogger("stonks_ai.db_password")

PASSWORD_MIN, PASSWORD_MAX = 8, 128


class PasswordError(Exception):
    pass


def validate_password(password: str) -> None:
    if not (PASSWORD_MIN <= len(password) <= PASSWORD_MAX):
        raise PasswordError(f"A senha deve ter de {PASSWORD_MIN} a {PASSWORD_MAX} caracteres.")
    if "\x00" in password:
        raise PasswordError("A senha tem um caractere inválido.")
    if not password.strip():
        raise PasswordError("A senha não pode ser só espaços.")


def _counts(path: Path, key: Optional[str]) -> Dict[str, int]:
    conn = open_raw(path, key)
    try:
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise PasswordError("A cópia convertida ficou corrompida; nada foi alterado.")
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        return {t: conn.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for t in tables}
    finally:
        conn.close()


def _convert(path: Path, old_key: Optional[str], new_key: Optional[str]) -> None:
    """Converte um arquivo de banco no lugar: cópia nova, conferência, troca."""
    tmp = path.with_name(path.name + ".convertendo")
    export_copy(path, old_key, tmp, new_key)
    try:
        if _counts(tmp, new_key) != _counts(path, old_key):
            raise PasswordError("A cópia convertida não bate com o original; nada foi alterado.")
        _replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _replace(new: Path, target: Path) -> None:
    """Troca o arquivo. No Windows falha se alguém ainda estiver com o banco aberto: tenta de novo."""
    for side in ("-wal", "-shm"):
        side_file = target.with_name(target.name + side)
        if side_file.exists() and side_file.stat().st_size:
            raise PasswordError("O banco ainda está em uso. Tente de novo em alguns segundos.")
        side_file.unlink(missing_ok=True)
    for attempt in range(20):
        try:
            os.replace(new, target)
            return
        except PermissionError:
            if attempt == 19:
                raise PasswordError("O banco ainda está em uso. Tente de novo em alguns segundos.")
            time.sleep(0.1)


def _opens_with(path: Path, key: Optional[str]) -> bool:
    if key is None:
        return not is_encrypted(path)
    try:
        open_raw(path, key).close()
        return True
    except Exception:
        return False


def change_database_key(new_key: Optional[str]) -> Dict[str, Any]:
    """
    Cifra o banco (estava sem senha), troca a senha ou remove a criptografia (new_key None).
    Também converte os backups que abrem com a senha antiga.
    """
    if new_key is not None:
        validate_password(new_key)
    old_key = db.key
    if db.sealed:
        raise PasswordError("Digite a senha do app antes.")
    path = db.db_path
    with db.exclusive():
        db.close()
        if path.exists():
            _convert(path, old_key, new_key)
        db.set_key(new_key)
    # Só para a tela de bloqueio explicar: um arquivo que não abre sem senha pode estar
    # corrompido se ninguém definiu senha (o arquivo cifrado e o corrompido são iguais por fora)
    config.set(new_key is not None, "security", "db_encrypted")

    converted = skipped = 0
    for item in backup.list_backups():
        file = backup.BACKUP_DIR / item["name"]
        if not _opens_with(file, old_key):
            skipped += 1  # de outra senha: continua como está
            continue
        try:
            _convert(file, old_key, new_key)
            converted += 1
        except Exception as e:
            logger.warning("Backup %s não foi convertido: %s", file.name, e)
            skipped += 1
    return {"encrypted": new_key is not None, "backups_converted": converted, "backups_skipped": skipped}
