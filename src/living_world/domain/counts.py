"""Quantity changes shared by item, receipt and event counts."""


def increase[K](table: dict[K, int], item: K, delta: int) -> None:
    table[item] = table.get(item, 0) + delta
