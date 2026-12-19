"""
Relatório do mês em PDF, para ler, imprimir ou mandar para alguém (ADR 032).

Desenhado com o PyMuPDF, que o app já usa para ler extratos: nada novo a instalar.

Contas, metas e carteira só existem com o valor de agora (o app não guarda o histórico
delas), então só entram no relatório do mês em andamento: no de um mês passado, pareceriam
ser os valores daquela época.
"""

import calendar
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import pymupdf

from stonks_ai.database import db
from stonks_ai.models.account import Account
from stonks_ai.models.category import Category
from stonks_ai.models.financial_goal import FinancialGoal
from stonks_ai.models.transaction import Transaction
from stonks_ai.reports import MONTHS
from stonks_ai.utils import portfolio
from stonks_ai.utils.finance_utils import get_month_summary
from stonks_ai.utils.insights import _brl, _month_name, month_insights

WIDTH, HEIGHT = pymupdf.paper_size("a4")
MARGIN = 48
BOTTOM = HEIGHT - 56
ROW = 18
TOP_EXPENSES = 10

INK = (0.06, 0.11, 0.24)
MUTED = (0.40, 0.45, 0.54)
LINE = (0.87, 0.89, 0.92)
BRAND = (0.12, 0.31, 0.85)
TRACK = (0.93, 0.94, 0.97)
RED = (0.75, 0.16, 0.16)

REGULAR = pymupdf.Font("helv")
BOLD = pymupdf.Font("hebo")


class EmptyMonth(ValueError):
    """Não há transações no mês pedido."""


def money(value: float) -> str:
    return ("-" if round(value, 2) < 0 else "") + _brl(abs(value))


def _number(value: float) -> str:
    """Quantidade de cotas: até 8 casas, sem zeros à direita ("1.500", "0,0035")."""
    whole, _, cents = f"{value:,.8f}".partition(".")
    cents = cents.rstrip("0")
    return whole.replace(",", ".") + ("," + cents if cents else "")


def _printable(text: Any) -> str:
    """Tira o que a fonte não desenha (emojis do extrato virariam quadradinhos) e quebras de linha."""
    return " ".join("".join(c if c.isspace() or REGULAR.has_glyph(ord(c)) else " " for c in str(text)).split())


class Column:
    def __init__(self, title: str, width: float, right: bool = False):
        self.title, self.width, self.right = title, width, right


class Report:
    """Folhas A4 preenchidas de cima para baixo, com quebra de página."""

    def __init__(self, title: str, footer: str):
        self.doc = pymupdf.open()
        self.doc.set_metadata({"title": title, "creator": "Stonks AI", "producer": "Stonks AI"})
        self.footer = footer
        self._new_page()

    def _new_page(self) -> None:
        self.page = self.doc.new_page(width=WIDTH, height=HEIGHT)
        self.y = float(MARGIN)

    def need(self, height: float) -> bool:
        """Garante espaço na página; True se precisou abrir outra."""
        if self.y + height <= BOTTOM:
            return False
        self._new_page()
        return True

    def text(self, x: float, y: float, value: Any, size: float = 10, color=INK, bold: bool = False,
             width: Optional[float] = None, right: bool = False) -> None:
        """Escreve numa linha. Com `width`, corta com reticências e pode alinhar à direita."""
        font, value = BOLD if bold else REGULAR, _printable(value)
        if width is not None and font.text_length(value, size) > width:
            while value and font.text_length(value + "…", size) > width:
                value = value[:-1]
            value = value.rstrip() + "…"
        if right and width is not None:
            x += width - font.text_length(value, size)
        if value:
            writer = pymupdf.TextWriter(self.page.rect, color=color)
            writer.append((x, y), value, font=font, fontsize=size)
            writer.write_text(self.page)

    def paragraph(self, value: str, size: float = 10, color=INK) -> None:
        """Texto corrido, quebrado por palavras."""
        width, line = WIDTH - 2 * MARGIN, ""
        for word in [*_printable(value).split(), None]:
            attempt = f"{line} {word}".strip() if word is not None else None
            if attempt is not None and (not line or REGULAR.text_length(attempt, size) <= width):
                line = attempt
                continue
            self.need(size + 4)
            self.y += size + 4
            self.text(MARGIN, self.y, line, size, color)
            line = word or ""

    def heading(self, title: str) -> None:
        self.need(34 + 3 * ROW)  # o título nunca fica sozinho no fim da página
        self.y += 34
        self.text(MARGIN, self.y, title, 13, bold=True)
        self.y += 8

    def rule(self) -> None:
        self.page.draw_line((MARGIN, self.y), (WIDTH - MARGIN, self.y), color=LINE, width=0.6)

    def table(self, columns: Sequence[Column], rows: Sequence[Sequence[Any]], total: Optional[Sequence[Any]] = None) -> None:
        """Células: texto, (texto, cor), ou um float de 0 a 1, desenhado como barra."""
        def header() -> None:
            self.y += 13
            self._cells(columns, [(c.title, MUTED) for c in columns], size=8.5)
            self.y += 5
            self.rule()

        header()
        for i, row in enumerate([*rows, *([total] if total else [])]):
            if self.need(ROW):
                header()
            is_total = bool(total) and i == len(rows)
            self.y += ROW - 5
            self._cells(columns, row, bold=is_total)
            self.y += 5
            if not is_total:
                self.rule()

    def _cells(self, columns: Sequence[Column], row: Sequence[Any], size: float = 9.5, bold: bool = False) -> None:
        x = float(MARGIN)
        for column, cell in zip(columns, row):
            inner = column.width - 10
            if isinstance(cell, float):
                bar = pymupdf.Rect(x, self.y - 7, x + inner, self.y)
                self.page.draw_rect(bar, color=None, fill=TRACK)
                if cell > 0:
                    bar.x1 = x + inner * min(cell, 1.0)
                    self.page.draw_rect(bar, color=None, fill=BRAND)
            else:
                value, color = cell if isinstance(cell, tuple) else (cell, INK)
                # A última coluna encosta na margem direita
                last = column is columns[-1]
                self.text(x, self.y, value, size, color, bold, width=column.width if last else inner, right=column.right)
            x += column.width

    def save(self, path: Path) -> None:
        total = self.doc.page_count
        for number in range(total):
            self.page = self.doc[number]
            self.text(MARGIN, HEIGHT - 30, self.footer, 8, MUTED)
            self.text(MARGIN, HEIGHT - 30, f"Página {number + 1} de {total}", 8, MUTED,
                      width=WIDTH - 2 * MARGIN, right=True)
        self.doc.subset_fonts()
        self.doc.save(path, garbage=4, deflate=True)
        self.doc.close()


# ── Conteúdo ────────────────────────────────────────────────────────────

def _shift(year: int, month: int, delta: int) -> Tuple[int, int]:
    index = year * 12 + month - 1 + delta
    return index // 12, index % 12 + 1


def _top_expenses(start: datetime, end: datetime) -> List[Tuple[datetime, str, str, float]]:
    with db.session() as s:
        return [
            (t.date, t.description, t.category_name or "Sem categoria", t.amount)
            for t in s.query(Transaction)
            .filter(Transaction.type == "expense", Transaction.date >= start, Transaction.date < end)
            .order_by(Transaction.amount.desc(), Transaction.date).limit(TOP_EXPENSES).all()
        ]


def _limits() -> Dict[str, float]:
    with db.session() as s:
        return {c.name: c.budget_limit / 100 for c in s.query(Category).filter(Category.budget_limit > 0).all()}


def month_report(year: int, month: int, today: Optional[date] = None,
                 fetch: Optional[Callable[[str], Any]] = None) -> Report:
    """Relatório do mês. No mês em andamento, conta só até hoje (o agendado ainda não saiu)."""
    today = today or date.today()
    current = (year, month) == (today.year, today.month)
    last_day = today.day if current else calendar.monthrange(year, month)[1]
    start, end = datetime(year, month, 1), datetime(year, month, last_day) + timedelta(days=1)
    summary = get_month_summary(year, month, until=end.replace(tzinfo=timezone.utc))
    if not summary["transaction_count"]:
        raise EmptyMonth("Não há transações neste mês para o relatório.")
    previous = get_month_summary(*_shift(year, month, -1))
    name = _month_name(month)

    title = f"{name.capitalize()} de {year}"
    r = Report(f"Stonks AI: {title}", f"Stonks AI · {title} · gerado em {today:%d/%m/%Y}")
    r.y += 8
    r.text(MARGIN, r.y, "RELATÓRIO DO MÊS", 8.5, BRAND, bold=True)
    r.y += 28
    r.text(MARGIN, r.y, title, 24, bold=True)
    if current:
        r.y += 18
        r.text(MARGIN, r.y, f"Até hoje, {today:%d/%m/%Y}. O que está agendado para depois não entra.", 10, MUTED)

    # Números do mês
    r.y += 34
    third = (WIDTH - 2 * MARGIN) / 3
    prev_name = _month_name(_shift(year, month, -1)[1]) + (" inteiro" if current else "")
    for i, (label, key) in enumerate((("Receitas", "total_income"), ("Despesas", "total_expense"), ("Saldo", "balance"))):
        x, value = MARGIN + i * third, summary[key]
        r.text(x, r.y, label, 9.5, MUTED)
        r.text(x, r.y + 22, money(value), 17, RED if value < 0 else INK, bold=True, width=third - 10)
        if previous["transaction_count"]:
            r.text(x, r.y + 38, f"{prev_name}: {money(previous[key])}", 8.5, MUTED, width=third - 10)
    r.y += 42

    highlights = month_insights(year, month, today=today)
    if highlights:
        r.heading("Destaques")
        for item in highlights:
            r.need(2 * ROW)
            r.y += 15
            r.text(MARGIN, r.y, item["headline"], 10, bold=True, width=WIDTH - 2 * MARGIN)
            r.paragraph(item["message"], color=MUTED)
            r.y += 4

    if summary["total_expense"] > 0:
        r.heading("Despesas por categoria")
        limits, spending = _limits(), summary["spending_by_category"]
        biggest = max(spending.values())
        rows = []
        for cat, amount in sorted(spending.items(), key=lambda kv: -kv[1]):
            limit = limits.get(cat)
            rows.append([
                cat, float(amount / biggest), money(amount), f"{amount / summary['total_expense'] * 100:.0f}%",
                "" if not limit else (money(limit), RED if amount > limit else MUTED),
            ])
        r.table([Column("Categoria", 130), Column("", 159), Column("Gasto", 90, True), Column("%", 40, True),
                 Column("Limite", 80, True)], rows, ["Total", "", money(summary["total_expense"]), "", ""])
        if any(limits.get(c, amount) < amount for c, amount in spending.items()):
            r.y += 4
            r.paragraph("Limite em vermelho: a categoria passou do orçamento.", 8.5, MUTED)

        r.heading("Maiores despesas")
        r.table([Column("Data", 60), Column("Descrição", 229), Column("Categoria", 120), Column("Valor", 90, True)],
                [[f"{day:%d/%m}", text, cat, money(amount)] for day, text, cat, amount in _top_expenses(start, end)])

    r.heading("Últimos 6 meses")
    rows = []
    for delta in range(-5, 1):
        y, m = _shift(year, month, delta)
        s = summary if delta == 0 else get_month_summary(y, m)
        rows.append([f"{MONTHS[m - 1]}/{y}" + (" (até hoje)" if current and delta == 0 else ""),
                     money(s["total_income"]), money(s["total_expense"]),
                     (money(s["balance"]), RED if s["balance"] < 0 else INK)])
    r.table([Column("Mês", 169), Column("Receitas", 110, True), Column("Despesas", 110, True),
             Column("Saldo", 110, True)], rows)

    if current:
        _today_sections(r, fetch)
    return r


def _today_sections(r: Report, fetch: Optional[Callable[[str], Any]]) -> None:
    """Contas, metas e carteira, com os valores de hoje."""
    with db.session() as s:
        accounts = [(a.name, a.balance or 0.0, a.currency or "BRL")
                    for a in s.query(Account).filter(Account.is_active == 1).order_by(Account.created_at).all()]
        goals = [g.to_dict() for g in s.query(FinancialGoal).filter(FinancialGoal.status == "active")
                 .order_by(FinancialGoal.created_at).all()]

    if any(balance for _, balance, _ in accounts):
        r.heading("Contas hoje")
        # Contas em outra moeda aparecem, mas não somam com as em reais
        reais = sum(balance for _, balance, currency in accounts if currency == "BRL")
        r.table([Column("Conta", 349), Column("Saldo", 150, True)],
                [[name, money(b) if currency == "BRL" else f"{currency} {_number(round(b, 2))}"]
                 for name, b, currency in accounts], ["Total em reais", money(reais)])

    if goals:
        r.heading("Metas")
        r.table([Column("Meta", 150), Column("", 109), Column("Guardado", 90, True), Column("Alvo", 90, True),
                 Column("Prazo", 60, True)],
                [[g["name"], float(g["current_amount"] / g["target_amount"]) if g["target_amount"] else 0.0,
                  money(g["current_amount"]), money(g["target_amount"]),
                  f"{datetime.fromisoformat(g['deadline']):%m/%Y}" if g["deadline"] else "sem prazo"] for g in goals])

    data = portfolio.overview(fetch)
    if data["positions"]:
        totals = data["totals"]
        r.heading("Carteira hoje")
        r.table([Column("Ativo", 89), Column("Quantidade", 100, True), Column("Custo", 105, True),
                 Column("Valor hoje", 105, True), Column("Resultado", 100, True)],
                [[p["ticker"], _number(p["quantity"]), money(p["cost"]),
                  money(p["market_value"]) if p["price"] else "sem cotação",
                  "" if p["result"] is None else (money(p["result"]), RED if p["result"] < 0 else INK)]
                 for p in data["positions"]],
                ["Total", "", money(totals["invested"]), money(totals["market_value"]), money(totals["result"])])
        if totals["missing_quotes"]:
            r.y += 4
            r.paragraph("Ativos sem cotação agora entram no total pelo custo.", 8.5, MUTED)
