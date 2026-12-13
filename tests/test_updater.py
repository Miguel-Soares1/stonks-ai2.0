"""Atualização automática do app instalado (ADR 030), com o GitHub simulado."""

import hashlib
import json

import httpx
import pytest

from desktop import updater

INSTALLER = b"MZ" + b"\x00" * 5000  # conteúdo falso do instalador
SHA = hashlib.sha256(INSTALLER).hexdigest()
ASSET_URL = "https://github.com/Miguel-Soares1/stonks-ai2.0/releases/download/v0.4.0/StonksAI-Setup-0.4.0.exe"
CDN_URL = "https://release-assets.githubusercontent.com/github-production-release-asset/1/abc"


def release(version="0.4.0", digest=f"sha256:{SHA}", url=ASSET_URL, size=len(INSTALLER), **extra):
    return {
        "tag_name": f"v{version}", "draft": False, "prerelease": False, "html_url": "https://github.com/x",
        "body": "Novidades", **extra,
        "assets": [{"name": f"StonksAI-Setup-{version}.exe", "size": size, "digest": digest,
                    "browser_download_url": url}],
    }


def github(rel=None, status=200, content=INSTALLER, cdn=CDN_URL):
    """GitHub falso: API do último release, link do asset que redireciona para o CDN, e o CDN."""
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(str(req.url))
        if req.url.host == "api.github.com":
            return httpx.Response(status, json=rel if rel is not None else {})
        if req.url.host == "github.com":
            return httpx.Response(302, headers={"Location": cdn})
        return httpx.Response(200, content=content)

    client = updater._client(5, transport=httpx.MockTransport(handler))
    client.seen = seen
    return client


_real_latest = updater.latest_release
_real_download = updater.download


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "UPDATES_DIR", tmp_path / "atualizacoes")
    monkeypatch.setattr(updater, "__version__", "0.3.0")
    updater._set(status="idle")


def test_parse_version():
    assert updater.parse_version("v0.3.0") == (0, 3, 0)
    assert updater.parse_version("1.10.2") == (1, 10, 2)
    assert updater.parse_version("0.3") is None
    assert updater.parse_version("v0.3.0-beta") is None


def test_newer_release_is_found():
    info = updater.latest_release(github(release()))
    assert info["version"] == "0.4.0" and info["sha256"] == SHA and info["size"] == len(INSTALLER)


@pytest.mark.parametrize("rel,status", [
    (release("0.3.0"), 200),          # mesma versão
    (release("0.2.9"), 200),          # mais antiga: nunca volta
    ({}, 404),                        # nenhum release publicado
    (release(prerelease=True), 200),  # pré-lançamento
    ({**release(), "assets": [{"name": "outro.zip", "size": 1, "digest": "sha256:00",
                               "browser_download_url": ASSET_URL}]}, 200),
])
def test_no_update(rel, status):
    assert updater.latest_release(github(rel, status)) is None


def test_release_without_sha256_is_refused():
    with pytest.raises(updater.UpdateError, match="SHA-256"):
        updater.latest_release(github(release(digest=None)))


def test_asset_outside_github_is_refused():
    with pytest.raises(updater.UpdateError, match="não permitido"):
        updater.latest_release(github(release(url="https://exemplo.com/StonksAI-Setup-0.4.0.exe")))


def test_download_checks_hash_and_marks_pending():
    client = github(release())
    path = updater.download(updater.latest_release(client), client)
    assert path.read_bytes() == INSTALLER
    assert client.seen[-1] == CDN_URL  # seguiu o redirecionamento do GitHub
    pending = updater.pending_installer()
    assert pending["version"] == "0.4.0" and pending["path"] == path


def test_download_with_wrong_content_is_discarded():
    client = github(release(), content=b"MZ" + b"\x01" * 5000)
    with pytest.raises(updater.UpdateError, match="não confere"):
        updater.download(updater.latest_release(client), client)
    assert not any(updater.UPDATES_DIR.iterdir())
    assert updater.pending_installer() is None


def test_redirect_outside_github_is_blocked_before_request():
    client = github(release(), cdn="https://malicioso.example/instalador.exe")
    with pytest.raises(updater.UpdateError, match="não permitido"):
        updater.download(updater.latest_release(client), client)
    assert not any("malicioso" in u for u in client.seen)  # nem chegou a pedir


def test_tampered_installer_is_not_run():
    client = github(release())
    path = updater.download(updater.latest_release(client), client)
    path.write_bytes(INSTALLER + b"virus")
    assert updater.pending_installer() is None
    assert not path.exists()  # limpo


def test_pending_from_current_or_older_version_is_cleaned(monkeypatch):
    client = github(release())
    path = updater.download(updater.latest_release(client), client)
    monkeypatch.setattr(updater, "__version__", "0.4.0")  # já atualizou
    assert updater.pending_installer() is None
    assert not path.exists()


def test_install_now_runs_installer_and_quits(monkeypatch):
    client = github(release())
    updater.download(updater.latest_release(client), client)
    ran, quit_calls = [], []
    monkeypatch.setattr(updater, "run_installer", lambda info: ran.append(info["version"]))
    monkeypatch.setattr(updater, "_quit", lambda: quit_calls.append(True))
    updater.install_now()
    assert ran == ["0.4.0"] and quit_calls == [True]


def test_install_now_without_download():
    with pytest.raises(updater.UpdateError):
        updater.install_now()


def test_installer_args_reopen_the_app():
    assert "/AUTOUPDATE" in updater.INSTALLER_ARGS and "/SILENT" in updater.INSTALLER_ARGS


def test_check_and_download_states(monkeypatch):
    monkeypatch.setattr(updater, "supported", lambda: False)
    updater.check_and_download()
    assert updater.status()["status"] == "unsupported"

    monkeypatch.setattr(updater, "supported", lambda: True)
    client = github(release())
    monkeypatch.setattr(updater, "latest_release", lambda: _real_latest(client))
    monkeypatch.setattr(updater, "download", lambda info: _real_download(info, client))
    updater.check_and_download()
    st = updater.status()
    assert st["status"] == "ready" and st["version"] == "0.4.0"
    assert json.loads((updater.UPDATES_DIR / updater.PENDING_FILE).read_text(encoding="utf-8"))["version"] == "0.4.0"


def test_offline_is_quiet(monkeypatch):
    monkeypatch.setattr(updater, "supported", lambda: True)

    def offline():
        raise httpx.ConnectError("sem internet")

    monkeypatch.setattr(updater, "latest_release", offline)
    updater.check_and_download()
    assert updater.status()["status"] == "error"


def test_routes(monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    import desktop.api as api
    from tests.test_rules_insights_lock import FakeConfig

    monkeypatch.setattr(updater, "config", FakeConfig())
    with TestClient(api.app, base_url="http://127.0.0.1") as c:
        st = c.get("/api/update").json()
        assert st["supported"] is False and st["enabled"] is True and st["current"] == "0.3.0"
        assert c.post("/api/update/check").status_code == 422  # rodando pelo código-fonte
        assert c.put("/api/settings/auto-update", json={"enabled": False}).json()["enabled"] is False
        assert c.post("/api/update/install").status_code == 422  # nada baixado
