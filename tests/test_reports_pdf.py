"""Relatório do mês em PDF (ADR 032)."""

from datetime import date, datetime
from types import SimpleNamespace

import pymupdf
import pytest

from stonks_ai import reports, reports_pdf
from stonks_ai.database import db
from stonks_ai.models.account import Account
from stonks_ai.models.category import Category
from stonks_ai.models.financial_goal import FinancialGoal
from stonks_ai.utils import portfolio
from tests.test_reports import add_op, add_tx, export_to_tmp  # noqa: F401 — fixture reaproveitada

TODAY = date(2026, 2, 20)


@pytest.fixture(autouse=True)
def fresh_quotes():
    portfolio.clear_quote_cache()
    yield
    portfolio.clear_quote_cache()


def offline(ticker):
    raise OSError("sem internet")


def pages(report):
    with pymupdf.open(reports.save(report, "r.pdf")) as doc:
        return [" ".join(p.get_text().split()) for p in doc]


def text(report):
    return " ".join(pages(report))


def add(obj):
    with db.session() as s:
        s.add(obj)


def test_current_month_stops_today():
    add_tx((2026, 2, 1), "Salário", 5000, "income", "Salário")
    add_tx((2026, 2, 10), "Mercado", 1234.5)
    add_tx((2026, 2, 20), "Uber", 40, category="Transporte")
    add_tx((2026, 2, 25), "Aluguel agendado", 1500, category="Moradia")  # depois de "hoje"
    add_tx((2026, 1, 10), "Mercado de janeiro", 300)

    out = text(reports_pdf.month_report(2026, 2, today=TODAY, fetch=offline))
    assert "Fevereiro de 2026" in out and "Até hoje, 20/02/2026" in out
    assert "R$ 5.000,00" in out and "R$ 1.274,50" in out and "R$ 3.725,50" in out
    assert "Aluguel" not in out and "Moradia" not in out
    assert "janeiro inteiro: R$ 300,00" in out
    assert "Fev/2026 (até hoje)" in out and "Set/2025" in out and "Ago/2025" not in out
    assert "Página 1 de" in out


def test_past_month_is_whole_and_has_no_present_values():
    """Contas, metas e carteira só existem com o valor de hoje: fora do relatório de um mês passado."""
    add_tx((2026, 1, 31), "Último dia", 77)
    add(Account(name="Banco Azul", balance=900))
    add(FinancialGoal(name="Viagem", target_amount=1000, current_amount=250, status="active"))
    add_op("buy", (2026, 1, 5), qty=10, price=30)

    out = text(reports_pdf.month_report(2026, 1, today=TODAY, fetch=offline))
    assert "Último dia" in out and "Até hoje" not in out and "até hoje" not in out
    for absent in ("Banco Azul", "Viagem", "PETR4"):
        assert absent not in out


def test_accounts_goals_and_portfolio_today():
    add_tx((2026, 2, 2), "Mercado", 10)
    add(Account(name="Banco Azul", balance=-50))
    add(Account(name="Conta em dólar", balance=1500.5, currency="USD"))
    add(FinancialGoal(name="Viagem", target_amount=1000, current_amount=250, status="active",
                      deadline=datetime(2026, 12, 1)))
    add_op("buy", (2026, 1, 5), qty=100, price=30)
    add_op("buy", (2026, 1, 5), ticker="VALE3", qty=10, price=60)

    def fetch(ticker):
        if ticker != "PETR4":
            raise OSError("sem internet")
        return SimpleNamespace(price=25.0, change_percent=1.0, name="Petrobras")

    out = text(reports_pdf.month_report(2026, 2, today=TODAY, fetch=fetch))
    assert "Total em reais -R$ 50,00" in out and "USD 1.500,5" in out  # moedas diferentes não se somam
    assert "Viagem" in out and "12/2026" in out
    assert "PETR4 100 R$ 3.000,00 R$ 2.500,00 -R$ 500,00" in out
    assert "sem cotação" in out and "entram no total pelo custo" in out


def test_budget_limit_only_for_categories_that_have_one():
    with db.session() as s:
        s.query(Category).filter(Category.name == "Transporte").delete()
        s.add(Category(name="Transporte", budget_limit=10_000))
    add_tx((2026, 1, 2), "Uber", 150, category="Transporte")
    out = text(reports_pdf.month_report(2026, 1, today=TODAY))
    assert "R$ 100,00" in out and "passou do orçamento" in out


def test_highlights_say_which_category():
    """A mensagem sozinha ("Já foram R$ 150 de um limite de R$ 100") não diz de quê."""
    with db.session() as s:
        s.query(Category).filter(Category.name == "Transporte").delete()
        s.add(Category(name="Transporte", budget_limit=10_000))
    add_tx((2026, 2, 2), "Uber", 150, category="Transporte")
    out = text(reports_pdf.month_report(2026, 2, today=TODAY, fetch=offline))
    assert "Transporte já passou do limite Já foram R$ 150,00" in out


def test_many_rows_break_pages_and_repeat_the_header():
    for i in range(60):
        add_tx((2026, 1, 1 + i % 28), f"Compra {i}", 10 + i, category=f"Categoria {i:02d}")
    found = pages(reports_pdf.month_report(2026, 1, today=TODAY))
    assert len(found) >= 3
    assert found[1].startswith("Categoria Gasto % Limite")
    assert all(f"Página {n} de {len(found)}" in page for n, page in enumerate(found, start=1))
    assert all(f"Categoria {i:02d}" in " ".join(found) for i in range(60))


def test_odd_descriptions():
    add_tx((2026, 1, 3), "🍕 Pizza\n<b>do</b> João & Cia — 50%", 60)
    add_tx((2026, 1, 4), "🍕🍕", 50)
    add_tx((2026, 1, 5), "Descrição comprida demais para a coluna " * 5, 40)
    out = text(reports_pdf.month_report(2026, 1, today=TODAY))
    assert "Pizza <b>do</b> João & Cia — 50%" in out
    assert "…" in out


def test_empty_month():
    with pytest.raises(reports_pdf.EmptyMonth):
        reports_pdf.month_report(2026, 1, today=TODAY)


@pytest.mark.parametrize("value, expected", [
    (0, "R$ 0,00"), (-0.001, "R$ 0,00"), (1234567.891, "R$ 1.234.567,89"), (-5, "-R$ 5,00")])
def test_money(value, expected):
    assert reports_pdf.money(value) == expected


@pytest.mark.parametrize("value, expected", [
    (1500, "1.500"), (0.0035, "0,0035"), (10_000_000, "10.000.000"), (100, "100")])
def test_number(value, expected):
    assert reports_pdf._number(value) == expected


def test_export_route(export_to_tmp):  # noqa: F811
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    import desktop.api as api

    with TestClient(api.app, base_url="http://127.0.0.1") as c:
        empty = c.post("/api/export/month", json={"year": 2020, "month": 1})
        assert empty.status_code == 422 and "Não há transações" in empty.json()["detail"]
        add_tx((2020, 1, 5), "Mercado", 10)
        r = c.post("/api/export/month", json={"year": 2020, "month": 1})
        assert r.status_code == 200 and r.json()["name"] == "stonks-relatorio-2020-01.pdf"
        assert (export_to_tmp / "stonks-relatorio-2020-01.pdf").read_bytes().startswith(b"%PDF")
        for body in ({"year": 2100, "month": 1}, {"year": 2020, "month": 13}, {"year": 2020}):
            assert c.post("/api/export/month", json=body).status_code == 422
        assert c.post("/api/export/show", json={"name": "nao-existe.pdf"}).status_code == 404
