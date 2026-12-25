"""RUB-04: ukuran kesepakatan antara dua penilai pada jawaban yang sama."""
STEP = 25


def compare(pairs: list[tuple[float, float]]) -> dict:
    """gap: selisih rata-rata (0-100). correlation: Pearson. qwk: quadratic weighted kappa pada skala 0,25,50,75,100."""
    n = len(pairs)
    if not n:
        return {"gap": None, "correlation": None, "qwk": None}
    xs, ys = zip(*pairs)
    mx, my = sum(xs) / n, sum(ys) / n
    sx, sy = sum((x - mx) ** 2 for x in xs), sum((y - my) ** 2 for y in ys)
    correlation = sum((x - mx) * (y - my) for x, y in pairs) / (sx * sy) ** 0.5 if sx and sy else None
    a, b = [round(x / STEP) for x in xs], [round(y / STEP) for y in ys]
    seen = sum((i - j) ** 2 for i, j in zip(a, b)) / n
    chance = sum((i - j) ** 2 for i in a for j in b) / n ** 2
    return {"gap": round(sum(abs(x - y) for x, y in pairs) / n, 2), "correlation": round(correlation, 3) if correlation is not None else None,
            "qwk": round(1 - seen / chance, 3) if chance else None}
