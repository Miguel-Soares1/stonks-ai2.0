"""Testes ponta a ponta do app desktop: a API real num processo à parte, clicada num navegador.

Rodam com dados falsos (STONKS_DATA_DIR numa pasta temporária) e sem internet nem IA:
as respostas da IA são simuladas no navegador. São pulados se o Playwright ou um
navegador não estiverem disponíveis. Navegador: Chromium do Playwright
(`playwright install chromium`) ou, no Windows, o Edge já instalado.
"""

import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
sync_api = pytest.importorskip("playwright.sync_api")

REPO = Path(__file__).resolve().parent.parent
VIEWS = ["inicio", "ativos", "watchlist", "comparar", "transacoes", "orcamento",
         "carteira", "contas", "metas", "alertas", "assistente", "ajustes"]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start_server(data_dir: Path, home: Path, log_path: Path, port: int):
    """Sobe a API real num processo à parte, com os dados em `data_dir`."""
    env = {**os.environ, "STONKS_DATA_DIR": str(data_dir), "PYTHONIOENCODING": "utf-8",
           # Exportações iriam para a pasta Downloads de quem roda os testes
           "USERPROFILE": str(home), "HOME": str(home)}
    env.pop("STONKS_API_TOKEN", None)
    log = open(log_path, "a")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "desktop.api:app", "--port", str(port)],
        cwd=REPO, env=env, stdout=log, stderr=subprocess.STDOUT,
    )
    url = f"http://127.0.0.1:{port}"
    for _ in range(120):
        try:
            urllib.request.urlopen(url + "/api/boot", timeout=1)
            return proc, log, url
        except OSError:
            time.sleep(0.25)
    _stop_server(proc, log)
    pytest.fail("A API não subiu a tempo.")


def _stop_server(proc, log) -> None:
    proc.terminate()
    proc.wait(timeout=10)
    log.close()


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    proc, log, url = _start_server(tmp_path_factory.mktemp("dados"), tmp_path_factory.mktemp("home"),
                                   tmp_path_factory.mktemp("log") / "server.log", _free_port())
    try:
        yield url
    finally:
        _stop_server(proc, log)


def call(base_url, method, path, body=None):
    req = urllib.request.Request(
        base_url + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        text = r.read().decode()
        return json.loads(text) if text else None


@pytest.fixture(scope="module")
def app_browser():
    with sync_api.sync_playwright() as p:
        channel = os.environ.get("STONKS_E2E_CHANNEL")
        tries = [channel] if channel else [None, "msedge"]
        for ch in tries:
            try:
                b = p.chromium.launch(channel=ch) if ch else p.chromium.launch()
                break
            except Exception:
                continue
        else:
            pytest.skip("Nenhum navegador para o Playwright (rode `playwright install chromium`).")
        yield b
        b.close()


@pytest.fixture
def page(app_browser, base_url):
    pg = app_browser.new_page(viewport={"width": 1366, "height": 860})
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.goto(base_url + "/#inicio")
    pg.wait_for_selector("#view section")
    yield pg
    pg.close()


def go(page, view):
    page.click(f'.nav-item[data-view="{view}"]')
    page.wait_for_selector(f'.nav-item[data-view="{view}"][aria-current="page"]')
    page.wait_for_load_state("networkidle")


def test_every_screen_opens(page):
    for view in VIEWS:
        go(page, view)
        assert not page.locator("#view .empty", has_text="Erro ao abrir a tela").count(), view
    assert page.errors == []


def test_floating_chat_shares_the_conversation(page):
    page.route("**/api/chat", lambda r: r.fulfill(
        status=200, content_type="text/plain; charset=utf-8", body="**Reserva** é dinheiro para emergências."))
    page.click("#chat-open")
    assert page.locator("#chat-drawer").is_visible()
    page.fill("#chat-drawer textarea", "O que é reserva?")
    page.keyboard.press("Enter")
    page.wait_for_selector("#chat-drawer .msg.assistant strong")

    page.keyboard.press("Escape")
    assert page.locator("#chat-drawer").is_hidden()
    go(page, "assistente")
    assert page.locator("#view .msg").count() == 2
    assert page.errors == []



def test_chat_proposal_is_saved_only_on_confirm(page, base_url):
    """A IA propõe dois lançamentos (ADR 027): o confirmado é gravado; o cancelado, não."""
    def proposal(desc, amount):
        return "\x1d" + json.dumps({
            "tipo": "transacao", "titulo": "Lançar despesa", "feito": "Despesa lançada.",
            "linhas": [["Descrição", desc], ["Valor", amount, "BRL"]],
            "corpo": {"description": desc, "amount": amount, "type": "expense", "date": date.today().isoformat(),
                      "category_name": "Alimentação", "account_id": None},
        }, ensure_ascii=False) + "\x1d"

    body = "Preparei os lançamentos: confirme abaixo." + proposal("Padaria do teste", 12.5) + proposal("Feira do teste", 30)
    page.route("**/api/chat", lambda r: r.fulfill(status=200, content_type="text/plain; charset=utf-8", body=body))
    go(page, "assistente")
    page.fill("#view textarea", "gastei 12,50 na padaria e 30 na feira")
    page.keyboard.press("Enter")
    cards = page.locator("#view .proposal")
    cards.nth(1).wait_for()
    assert "12,50" in cards.nth(0).inner_text()

    cards.nth(0).locator("[data-confirm]").click()
    page.wait_for_selector("#view .proposal-status.ok")
    page.locator("#view .proposal").nth(1).locator("[data-cancel]").click()
    page.wait_for_selector("#view .proposal-status:has-text('Cancelado')")

    names = [t["description"] for t in call(base_url, "GET", "/api/transactions?days=3650")]
    assert "Padaria do teste" in names and "Feira do teste" not in names
    assert page.errors == []


def test_chat_portfolio_operation_goes_to_the_portfolio(page, base_url):
    """Compra preparada pela IA (ADR 028): Confirmar grava na carteira pela rota da tela."""
    proposal = "\x1d" + json.dumps({
        "tipo": "operacao", "titulo": "Lançar na carteira", "feito": "Lançado na carteira: compra de BBAS3.",
        "linhas": [["Ativo", "BBAS3"], ["Quantidade", "7"], ["Preço de uma cota", 21.5, "BRL"]],
        "corpo": {"ticker": "BBAS3", "kind": "buy", "date": date.today().isoformat(), "quantity": 7,
                  "price": 21.5, "fees": 0, "amount": 150.5},
    }, ensure_ascii=False) + "\x1d"
    body = "Preparei a compra: confirme abaixo." + proposal
    page.route("**/api/chat", lambda r: r.fulfill(status=200, content_type="text/plain; charset=utf-8", body=body))
    go(page, "assistente")
    page.fill("#view textarea", "comprei 7 BBAS3 a 21,50")
    page.keyboard.press("Enter")
    page.locator("#view .proposal [data-confirm]").click()
    page.wait_for_selector("#view .proposal-status.ok")

    ops = call(base_url, "GET", "/api/portfolio/operations?ticker=BBAS3")
    try:
        assert [(o["kind"], o["quantity"], o["price"]) for o in ops] == [("buy", 7, 21.5)]
        assert page.errors == []
    finally:  # o banco é o mesmo para todos os testes e2e: a Carteira deles não vê esta compra
        for o in ops:
            call(base_url, "DELETE", f"/api/portfolio/operations/{o['id']}")

def test_hide_values_masks_money(page, base_url):
    call(base_url, "POST", "/api/transactions", {"description": "Salário", "amount": 5000, "type": "income"})
    page.reload()
    page.wait_for_selector("#kpis .kpi-value")
    page.click("#hide-toggle")
    page.wait_for_selector("#kpis .kpi-value")
    page.wait_for_load_state("networkidle")
    assert not re.findall(r"R\$\s?[\d.]+,\d\d", page.locator("#view").inner_text())
    page.click("#hide-toggle")  # devolve o estado para os outros testes
    page.wait_for_load_state("networkidle")


def test_scheduled_expense_is_not_spent_yet(page, base_url):
    today = date.today()
    if (today + timedelta(days=1)).month != today.month:
        pytest.skip("último dia do mês")
    call(base_url, "POST", "/api/transactions", {
        "description": "Academia", "amount": 99.9, "date": (today + timedelta(days=1)).isoformat(),
        "recurring_frequency": "monthly",
    })
    page.reload()
    page.locator("#kpis", has_text="agendado").wait_for()
    assert "R$ 99,90 agendado" in page.locator("#kpis").inner_text().replace(" ", " ")


def test_add_transaction_through_the_form(page):
    go(page, "transacoes")
    page.click("#add-btn")
    page.fill("dialog input[name=description]", "Padaria do bairro")
    page.fill("dialog input[name=amount]", "12.50")
    page.locator("dialog button[type=submit]").click()
    page.wait_for_selector("#tx-list td:has-text('Padaria do bairro')")
    assert page.locator(".toast", has_text="Transação adicionada").count()


def test_organize_with_ai_button(page):
    calls = {"post": 0}

    def fake(route):
        if route.request.method == "GET":
            return route.fulfill(json={"merchants": 3, "transactions": 4})
        calls["post"] += 1
        left = 3 - 2 * calls["post"]
        return route.fulfill(json={"asked": 2 if left >= 0 else 1, "categorized": 1, "transactions": 2,
                                   "remaining": max(left, 0)})

    page.route("**/api/categorize-ai", fake)
    go(page, "transacoes")
    page.click(".ai-sort button")
    page.wait_for_selector(".toast:has-text('A IA organizou')")
    assert calls["post"] == 2  # chamou até acabar


def test_windows_hello_unlock(page, base_url):
    """A tela com o Windows Hello ligado. O diálogo do Windows é simulado na resposta da API."""
    calls = []

    def with_hello(route):
        response = route.fetch()
        route.fulfill(response=response, json={**response.json(), "hello": True})

    def hello_dialog(route):
        calls.append(1)
        if len(calls) == 1:
            route.fulfill(status=401, json={"detail": "Verificação cancelada."})
        else:
            route.fulfill(json=call(base_url, "POST", "/api/lock/unlock", {"pin": "1234"}))

    page.route("**/api/lock", with_hello)
    page.route("**/api/lock/lock", with_hello)
    page.route("**/api/lock/unlock-hello", hello_dialog)
    call(base_url, "PUT", "/api/lock/pin", {"new_pin": "1234"})
    try:
        page.reload()
        page.click("#lock-now")
        page.wait_for_selector("#lock-hello", state="visible")
        assert calls == []  # acabou de bloquear: o diálogo não abre sozinho
        page.click("#lock-hello")
        page.wait_for_selector("#lock-error:has-text('Verificação cancelada')")
        page.click("#lock-hello")
        page.wait_for_selector("#lock-screen", state="hidden")
        page.wait_for_selector("#view section h1")
        assert len(calls) == 2

        # Bloqueou por falta de uso: ao voltar a usar, o diálogo abre sozinho
        call(base_url, "POST", "/api/lock/lock")
        with page.expect_response("**/api/lock/unlock-hello"):
            page.evaluate("location.hash = '#metas'")
        page.wait_for_selector("#lock-screen", state="hidden")
        assert len(calls) == 3

        # Nesta API não há janela do app: Ajustes mostra o motivo e não deixa ligar
        page.unroute("**/api/lock")
        page.evaluate("location.hash = '#ajustes'")
        page.wait_for_selector("#hello-note:has-text('janela do app')")
        assert page.is_disabled("input[name=hello]")
        assert page.errors == []
    finally:
        call(base_url, "POST", "/api/lock/unlock", {"pin": "1234"})
        call(base_url, "PUT", "/api/lock/pin", {"new_pin": "", "current_pin": "1234"})


def test_pin_lock_and_unlock(page, base_url):
    call(base_url, "PUT", "/api/lock/pin", {"new_pin": "1234"})
    try:
        page.reload()
        page.wait_for_selector("#lock-now", state="visible")
        page.click("#lock-now")
        page.wait_for_selector("#lock-screen", state="visible")
        assert page.locator("#view").inner_text() == ""  # nada de dados atrás do bloqueio

        page.fill("#lock-pin", "0000")
        page.click("#lock-form button")
        page.wait_for_selector("#lock-error:has-text('PIN incorreto')")

        page.fill("#lock-pin", "1234")
        page.click("#lock-form button")
        page.wait_for_selector("#lock-screen", state="hidden")
        page.wait_for_selector("#view section")
    finally:
        call(base_url, "PUT", "/api/lock/pin", {"new_pin": "", "current_pin": "1234"})


def test_app_password_encrypts_and_asks_on_open(app_browser, tmp_path):
    """Senha definida em Ajustes; "fechar e abrir o app" (reiniciar a API) pede a senha."""
    pytest.importorskip("sqlcipher3")
    data, home, log_path, port = tmp_path / "dados", tmp_path / "home", tmp_path / "server.log", _free_port()
    proc, log, url = _start_server(data, home, log_path, port)
    pg = app_browser.new_page(viewport={"width": 1366, "height": 860})
    try:
        call(url, "POST", "/api/transactions", {"description": "Conta secreta", "amount": 77, "date": date.today().isoformat()})
        pg.goto(url + "/#ajustes")
        pg.click("[data-pw=set]")
        pg.fill("#f-new_password", "minha senha longa")
        pg.fill("#f-confirm", "minha senha longa")
        pg.click("dialog .btn-primary")
        assert pg.locator("dialog[open] .form-error").inner_text() == ""  # o aviso é obrigatório
        pg.check("#f-ack")
        pg.click("dialog .btn-primary")
        pg.wait_for_selector("[data-pw=change]")
        assert (data / "stonks_ai.db").read_bytes()[:16] != b"SQLite format 3\x00"

        _stop_server(proc, log)
        proc, log, url = _start_server(data, home, log_path, port)
        pg.goto(url + "/#transacoes")
        pg.wait_for_selector("#lock-screen", state="visible")
        assert pg.get_attribute("#lock-pin", "aria-label") == "Senha"
        assert pg.locator("#view").inner_text() == ""
        assert pg.locator("#lock-note").is_hidden()  # a senha foi definida neste PC

        pg.fill("#lock-pin", "senha errada")
        pg.click("#lock-form button")
        pg.wait_for_selector("#lock-error:has-text('Senha incorreta')")
        pg.fill("#lock-pin", "minha senha longa")
        pg.click("#lock-form button")
        pg.wait_for_selector("#lock-screen", state="hidden")
        pg.wait_for_selector("text=Conta secreta")
    finally:
        pg.close()
        _stop_server(proc, log)


def test_import_b3_statement_into_portfolio(page, tmp_path):
    import pandas as pd

    path = tmp_path / "negociacao-2025.xlsx"
    pd.DataFrame(
        [["02/01/2025", "Compra", "Mercado à Vista", "-", "XP", "PETR4", 100, 30, 3000],
         ["03/01/2025", "Compra", "Mercado Fracionário", "-", "XP", "ITSA4F", 7, 10, 70]],
        columns=["Data do Negócio", "Tipo de Movimentação", "Mercado", "Prazo/Vencimento", "Instituição",
                 "Código de Negociação", "Quantidade", "Preço", "Valor"],
    ).to_excel(path, index=False)

    go(page, "carteira")
    page.set_input_files("#b3-input", str(path))
    page.wait_for_selector(".toast:has-text('2 operações importadas do extrato de Negociação')")
    page.wait_for_selector("#pf-positions td:has-text('ITSA4')", timeout=60000)
    assert page.locator("#pf-ops tbody tr").count() == 2
    assert page.errors == []


def test_add_crypto_purchase_through_the_form(page):
    go(page, "carteira")
    page.click("#op-add")
    page.fill("dialog.form-dialog input[name=ticker]", "btc")
    # O formulário troca "Cotas" por quantidade da moeda
    page.wait_for_selector("dialog.form-dialog .field:has-text('Quantidade (BTC)')")
    page.fill("dialog.form-dialog input[name=quantity]", "0.0035")
    page.fill("dialog.form-dialog input[name=price]", "600000")
    page.locator("dialog.form-dialog button[type=submit]").click()
    page.wait_for_selector(".toast:has-text('Compra de BTC lançada')")
    row = page.locator("#pf-positions tr", has_text="BTC")
    row.wait_for(timeout=60000)
    assert "Bitcoin" in row.inner_text()
    assert "0,0035" in row.inner_text()
    assert not row.locator("a.ticker").count()           # a tela Ativos não conhece cripto
    assert page.errors == []


def test_export_month_to_pdf(page, base_url):
    tx = call(base_url, "POST", "/api/transactions", {"description": "Mercado do PDF", "amount": 80})
    try:
        go(page, "inicio")
        page.click("#month-pdf")
        page.wait_for_selector("dialog.form-dialog h2:has-text('Relatório salvo')")
        assert ".pdf está em" in page.locator("dialog.form-dialog").inner_text()
        page.click("dialog.form-dialog button[value=cancel]")
        page.wait_for_selector("#month-pdf:not([disabled])")
        assert page.errors == []
    finally:
        call(base_url, "DELETE", f"/api/transactions/{tx['id']}")


def test_export_transactions_to_excel(page):
    go(page, "transacoes")
    page.click("#export-btn")
    page.locator("dialog.form-dialog button[type=submit]").click()
    page.wait_for_selector("dialog.form-dialog h2:has-text('Planilha salva')")
    assert ".xlsx está em" in page.locator("dialog.form-dialog").inner_text()
    page.click("dialog.form-dialog button[value=cancel]")
    assert page.errors == []
