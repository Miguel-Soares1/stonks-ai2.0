"""
Gerenciamento do banco de dados SQLite via SQLAlchemy.

Gerencia conexão, sessões, migrações e operações básicas de CRUD.
"""

import logging
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import DatabaseError as SA_DatabaseError, OperationalError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from stonks_ai.config import config

try:  # SQLCipher: só necessário para o banco protegido por senha (ADR 029)
    import sqlcipher3.dbapi2 as sqlcipher
except ImportError:  # pragma: no cover - depende da instalação
    sqlcipher = None

logger = logging.getLogger("stonks_ai.database")

# Schema version for migration tracking
SCHEMA_VERSION = 2

# Todo banco SQLite sem criptografia começa com estes 16 bytes; o do SQLCipher começa
# com bytes aleatórios (o sal da chave).
SQLITE_HEADER = b"SQLite format 3\x00"


def is_encrypted(path: Path) -> bool:
    """
    O arquivo é um banco cifrado (SQLCipher)? Sem o cabeçalho do SQLite e feito de páginas
    inteiras (tamanho múltiplo de 512). Arquivo vazio, inexistente ou de outro tamanho: não.
    """
    try:
        size = path.stat().st_size
        with open(path, "rb") as f:
            head = f.read(16)
    except OSError:
        return False
    return size >= 512 and size % 512 == 0 and head != SQLITE_HEADER


def encryption_available() -> bool:
    return sqlcipher is not None


def open_raw(path: Path, key: Optional[str] = None):
    """
    Conexão DB-API direta (sem SQLAlchemy). Com `key`, abre pelo SQLCipher e confere a
    senha; senha errada levanta sqlcipher.DatabaseError ("file is not a database").
    """
    if key is None:
        if is_encrypted(path):
            raise DatabaseError("DB-004", "O banco é protegido por senha.")
        return sqlite3.connect(str(path), check_same_thread=False)
    if sqlcipher is None:
        raise DatabaseError("DB-005", "A criptografia do banco não está instalada (pacote sqlcipher3).")
    conn = sqlcipher.connect(str(path), check_same_thread=False)
    try:
        # Senha errada não deve escrever no console (o SQLCipher registra o erro de HMAC)
        conn.execute("PRAGMA cipher_log_level = NONE")
        # PRAGMA não aceita parâmetro (?): a senha vai entre aspas, com as aspas dobradas
        conn.execute("PRAGMA key = '" + key.replace("'", "''") + "'")
        conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
    except Exception:
        conn.close()
        raise
    return conn


def export_copy(src: Path, src_key: Optional[str], dest: Path, dest_key: Optional[str]) -> None:
    """
    Copia o banco `src` para o arquivo novo `dest`, cifrando com `dest_key` (None = sem
    criptografia). Serve para cifrar, trocar a senha, decifrar e fazer backup.
    """
    if sqlcipher is None:
        raise DatabaseError("DB-005", "A criptografia do banco não está instalada (pacote sqlcipher3).")
    dest.unlink(missing_ok=True)
    # sqlcipher_export só existe no SQLCipher; ele também abre banco sem senha
    conn = open_raw(src, src_key) if src_key is not None else sqlcipher.connect(str(src))
    try:
        conn.execute("ATTACH DATABASE ? AS novo KEY ?", (str(dest), dest_key or ""))
        conn.execute("SELECT sqlcipher_export('novo')")
        version = int(conn.execute("PRAGMA user_version").fetchone()[0])
        conn.execute(f"PRAGMA novo.user_version = {version}")
        conn.execute("DETACH DATABASE novo")
    except Exception:
        conn.close()
        dest.unlink(missing_ok=True)
        raise
    conn.close()


class Base(DeclarativeBase):
    """Classe base declarativa para todos os modelos ORM."""

    pass


class DatabaseError(Exception):
    """Erro relacionado ao banco de dados."""

    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


class Database:
    """Gerenciador de conexão e operações do banco SQLite."""

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or config.db_path
        self._engine = None
        self._session_factory = None
        # Senha do banco cifrado: só na memória, enquanto o app está aberto
        self._key: Optional[str] = None
        # Segura conexões novas enquanto o arquivo do banco é trocado (cifrar, trocar a senha)
        self._gate = threading.RLock()
        self._connect()

    @contextmanager
    def exclusive(self) -> Generator[None, None, None]:
        """Nenhuma conexão nova abre enquanto durar (o arquivo do banco vai ser trocado)."""
        with self._gate:
            yield

    @property
    def encrypted(self) -> bool:
        return is_encrypted(self.db_path)

    @property
    def sealed(self) -> bool:
        """Banco cifrado e a senha ainda não foi digitada: nada pode ser lido."""
        return self._key is None and self.encrypted

    @property
    def key(self) -> Optional[str]:
        return self._key

    def check_key(self, key: str) -> bool:
        """A senha abre o banco? Não muda nada."""
        try:
            open_raw(self.db_path, key).close()
            return True
        except Exception:
            return False

    def set_key(self, key: Optional[str]) -> None:
        """Passa a abrir o banco com esta senha (None = sem criptografia). Recria as conexões."""
        self.close()
        self._key = key
        self._connect()

    def close(self) -> None:
        """Fecha as conexões abertas (antes de trocar o arquivo do banco)."""
        if self._engine is not None:
            self._engine.dispose()

    def _new_connection(self):
        """Cada conexão nova: SQLCipher com a senha, ou o sqlite3 comum sem criptografia."""
        with self._gate:
            if self._key is not None:
                return open_raw(self.db_path, self._key)
            if self.encrypted:
                raise DatabaseError("DB-004", "O banco é protegido por senha. Abra o app e digite a senha.")
            return sqlite3.connect(str(self.db_path), check_same_thread=False)

    def _connect(self) -> None:
        """Estabelece conexão com o banco SQLite."""
        try:
            # Garante que o diretório existe
            self.db_path.parent.mkdir(parents=True, exist_ok=True)

            # E028: Verifica espaço em disco
            self._check_disk_space()

            # Cria engine SQLAlchemy. A URL com o caminho do arquivo decide o pool (um
            # arquivo, não memória); quem abre cada conexão é o creator (com ou sem senha).
            db_url = f"sqlite:///{self.db_path}"
            self._engine = create_engine(
                db_url,
                echo=False,
                creator=self._new_connection,
            )

            # Configura SQLite para WAL mode (melhor performance concorrente)
            # Usar event.listen em vez de decorator para evitar registros duplicados
            # se _connect() for chamado novamente
            def _set_sqlite_pragma(dbapi_connection, connection_record):
                if isinstance(dbapi_connection, sqlite3.Connection) or (
                    sqlcipher is not None and isinstance(dbapi_connection, sqlcipher.Connection)
                ):
                    cursor = dbapi_connection.cursor()
                    cursor.execute("PRAGMA journal_mode=WAL")
                    cursor.execute("PRAGMA foreign_keys=ON")
                    cursor.execute("PRAGMA busy_timeout=5000")
                    cursor.close()

            event.listen(self._engine, "connect", _set_sqlite_pragma)

            self._session_factory = sessionmaker(
                bind=self._engine,
                expire_on_commit=False,
            )

        except DatabaseError:
            raise
        except SA_DatabaseError as e:
            # E026: Banco corrompido ou problema de integridade
            err_str = str(e).lower()
            if "database disk image is malformed" in err_str or "file is not a database" in err_str:
                raise DatabaseError(
                    "DB-001",
                    f"Banco de dados corrompido. Execute 'stonks db repair' "
                    f"ou delete {self.db_path}",
                )
            raise DatabaseError(
                "DB-003",
                f"Erro de banco de dados: {e}",
            )
        except Exception as e:
            raise DatabaseError(
                "DB-003",
                f"Falha ao conectar ao banco de dados: {e}",
            )

    def _check_disk_space(self) -> None:
        """E028: Verifica se há espaço em disco suficiente."""
        try:
            if self.db_path.exists():
                # Verifica espaço no filesystem
                stat = self.db_path.stat()
                # No Windows, usamos shutil para verificar espaço
                import shutil
                usage = shutil.disk_usage(self.db_path.parent)
                # Menos de 10MB livres
                if usage.free < 10 * 1024 * 1024:
                    raise DatabaseError(
                        "DB-003",
                        "Sem espaço em disco para salvar dados. "
                        "Libere espaço ou mude DATA_DIR.",
                    )
        except DatabaseError:
            raise
        except Exception:
            # Falha na verificação não deve impedir conexão
            pass

    def _check_schema_version(self) -> None:
        """E027: Verifica se o schema do banco está atualizado."""
        try:
            if not self.db_path.exists():
                return

            inspector = inspect(self._engine)
            tables = inspector.get_table_names()

            if not tables:
                return

            # Tenta ler versão do schema de uma tabela de metadados
            with self.session() as s:
                try:
                    result = s.execute(
                        text(
                            "SELECT value FROM user_preferences "
                            "WHERE key = 'schema_version'"
                        )
                    ).scalar()
                except Exception:
                    # Tabela user_preferences pode não existir ainda
                    result = None

            if result is not None:
                db_version = int(result)
                if db_version < SCHEMA_VERSION:
                    raise DatabaseError(
                        "DB-002",
                        f"Schema do banco desatualizado (v{db_version} -> v{SCHEMA_VERSION}). "
                        f"Execute 'stonks init' para migrar.",
                    )
            else:
                # Primeira execução ou sem metadados - versão é 1 após criação
                pass

        except DatabaseError:
            raise
        except Exception:
            # Se falhar, não bloqueia inicialização
            pass

    def initialize(self) -> None:
        """Cria todas as tabelas definidas nos modelos ORM."""
        try:
            from stonks_ai.models import __all_models__  # noqa: F401

            # Sem o cabeçalho do SQLite: cifrado (falta a senha) ou corrompido. Não dá para
            # distinguir pelo arquivo; o config diz se uma senha foi definida neste PC.
            if self.sealed:
                raise DatabaseError(
                    "DB-001",
                    "O banco não abre sem senha: está protegido por senha ou corrompido. "
                    f"Se nunca definiu uma senha, restaure um backup ou delete {self.db_path}",
                )

            # E026: Detecta corrupção antes de criar tabelas
            if self.db_path.exists():
                try:
                    with self.session() as s:
                        s.execute(text("SELECT COUNT(*) FROM sqlite_master"))
                except (SA_DatabaseError, OperationalError) as e:
                    err_str = str(e).lower()
                    if "database disk image is malformed" in err_str or "file is not a database" in err_str:
                        raise DatabaseError(
                            "DB-001",
                            f"Banco de dados corrompido. Execute 'stonks db repair' "
                            f"ou delete {self.db_path}",
                        )
                    raise

            Base.metadata.create_all(self._engine)
            self._add_missing_columns()

            # Salva versão do schema após criar tabelas
            try:
                with self.session() as s:
                    s.execute(
                        text(
                            "INSERT OR REPLACE INTO user_preferences "
                            "(key, value) VALUES ('schema_version', :ver)"
                        ),
                        {"ver": str(SCHEMA_VERSION)},
                    )
            except Exception:
                pass

            # Verifica se schema está atualizado
            self._check_schema_version()

        except DatabaseError:
            raise
        except Exception as e:
            raise DatabaseError(
                "DB-002",
                f"Erro ao inicializar schema do banco: {e}",
            )

    def _add_missing_columns(self) -> List[str]:
        """
        Migração leve: adiciona as colunas que um modelo ganhou depois que a tabela foi criada.

        create_all só cria tabelas que não existem; um banco de uma versão antiga ficaria
        sem as colunas novas e as consultas falhariam ("no such column"). Coluna NOT NULL
        sem valor padrão não dá para adicionar no SQLite e é pulada (com aviso).
        """
        inspector = inspect(self._engine)
        existing_tables = set(inspector.get_table_names())
        added: List[str] = []
        with self._engine.begin() as conn:
            for table in Base.metadata.sorted_tables:
                if table.name not in existing_tables:
                    continue
                present = {c["name"] for c in inspector.get_columns(table.name)}
                new_columns = [c for c in table.columns if c.name not in present]
                for column in new_columns:
                    default = column.default.arg if column.default is not None and column.default.is_scalar else None
                    if not column.nullable and default is None:
                        logger.warning("Coluna %s.%s não pôde ser adicionada (NOT NULL sem padrão)",
                                       table.name, column.name)
                        continue
                    col_type = column.type.compile(dialect=self._engine.dialect)
                    ddl = f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {col_type}'
                    if default is not None:
                        ddl += f" DEFAULT {int(default) if isinstance(default, bool) else repr(default)}"
                        if not column.nullable:
                            ddl += " NOT NULL"
                    conn.execute(text(ddl))
                    added.append(f"{table.name}.{column.name}")
                # Índices das colunas novas (os das antigas já existem)
                names = {c.name for c in new_columns}
                for index in table.indexes:
                    if names & {c.name for c in index.columns}:
                        index.create(conn, checkfirst=True)
        if added:
            logger.info("Colunas adicionadas ao banco: %s", ", ".join(added))
        return added

    @contextmanager
    def session(self) -> Generator[Session, None, None]:
        """Context manager para sessão do banco com rollback automático em erro."""
        if self._session_factory is None:
            raise DatabaseError("DB-001", "Banco de dados não inicializado.")

        session = self._session_factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def health_check(self) -> bool:
        """Verifica se o banco está acessível."""
        try:
            with self.session() as s:
                s.execute(text("SELECT 1"))
            return True
        except Exception:
            return False

    @property
    def engine(self):
        return self._engine


# Singleton global
db = Database()
