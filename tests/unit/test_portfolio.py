from decimal import Decimal

from market_maker.domain import Fill, Side
from market_maker.portfolio import PnLCalculator, PositionBook


def test_position_book_known_answer_pnl_and_flip():
    book = PositionBook("SAMPLE")
    calc = PnLCalculator()

    f1 = Fill(
        fill_id="f1",
        client_order_id="o1",
        symbol="SAMPLE",
        side=Side.BUY,
        price=Decimal("100"),
        size=Decimal("10"),
        fee=Decimal("1"),
        timestamp_ns=100,
    )
    assert book.apply_fill(f1)
    pnl1 = calc.compute(book, mark_price=Decimal("102"))
    assert pnl1.quantity == Decimal("10")
    assert pnl1.realized_pnl == Decimal("0")
    assert pnl1.unrealized_pnl == Decimal("20")
    assert pnl1.net_pnl == Decimal("19")

    f2 = Fill(
        fill_id="f2",
        client_order_id="o2",
        symbol="SAMPLE",
        side=Side.SELL,
        price=Decimal("105"),
        size=Decimal("4"),
        fee=Decimal("1"),
        timestamp_ns=200,
    )
    assert book.apply_fill(f2)
    pnl2 = calc.compute(book, mark_price=Decimal("102"))
    assert pnl2.quantity == Decimal("6")
    assert pnl2.realized_pnl == Decimal("20")
    assert pnl2.unrealized_pnl == Decimal("12")
    assert pnl2.net_pnl == Decimal("30")

    f3 = Fill(
        fill_id="f3",
        client_order_id="o3",
        symbol="SAMPLE",
        side=Side.SELL,
        price=Decimal("105"),
        size=Decimal("10"),
        fee=Decimal("1"),
        timestamp_ns=300,
    )
    assert book.apply_fill(f3)
    pnl3 = calc.compute(book, mark_price=Decimal("102"))
    assert pnl3.quantity == Decimal("-4")
    assert pnl3.realized_pnl == Decimal("50")
    assert pnl3.unrealized_pnl == Decimal("12")
    assert pnl3.net_pnl == Decimal("59")


def test_duplicate_fill_is_idempotent():
    book = PositionBook("SAMPLE")
    f1 = Fill(
        fill_id="dup-1",
        client_order_id="o1",
        symbol="SAMPLE",
        side=Side.BUY,
        price=Decimal("100"),
        size=Decimal("5"),
        fee=Decimal("0.5"),
        timestamp_ns=100,
    )
    assert book.apply_fill(f1) is True
    assert book.apply_fill(f1) is False
    assert book.quantity == Decimal("5")
    assert book.position.total_fees == Decimal("0.5")
    assert book.position.cash == Decimal("-500")
