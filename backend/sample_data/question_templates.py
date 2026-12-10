"""Generators for synthetic — but correct — sample questions.

Each topic has a few parameterised templates. Numbers are randomised, the correct
answer is computed, and plausible distractors are derived from common mistakes.
This gives 3,000 unique, answerable questions without any external data.
"""

import random
import string
from fractions import Fraction
from math import comb, floor, log2

Gen = tuple[str, list[str], int, str]  # text, options, correct_index, difficulty


# ---------- helpers ----------

def fmt(x: float) -> str:
    """12.0 -> '12', 12.5 -> '12.5', 1234567 -> '1,234,567'."""
    if isinstance(x, Fraction):
        x = float(x)
    if abs(x - round(x)) < 1e-9:
        return f"{int(round(x)):,}"
    return f"{x:,.2f}".rstrip("0").rstrip(".")


def frac(f: Fraction) -> str:
    return str(f.numerator) if f.denominator == 1 else f"{f.numerator}/{f.denominator}"


def pack(rng: random.Random, correct: str, distractors: list[str]) -> tuple[list[str], int]:
    """Pick 3 distinct distractors, shuffle with the correct answer, return (options, index)."""
    seen, picked = {correct}, []
    for d in distractors:
        if d not in seen:
            seen.add(d)
            picked.append(d)
        if len(picked) == 3:
            break
    filler = 2
    while len(picked) < 3:  # fallback so we always have 4 options
        cand = f"{correct} × {filler}"
        if cand not in seen:
            seen.add(cand)
            picked.append(cand)
        filler += 1
    options = picked + [correct]
    rng.shuffle(options)
    return options, options.index(correct)


def numeric(rng: random.Random, ans: float, step: float, unit: str = "", prefix: str = "") -> tuple[list[str], int]:
    cands = [ans + step, ans - step, ans + 2 * step, ans * 2, ans - 2 * step, ans + 3 * step, ans / 2]
    cands = [c for c in cands if c > 0 and abs(c - ans) > 1e-9]
    show = lambda v: f"{prefix}{fmt(v)}{unit}"  # noqa: E731
    return pack(rng, show(ans), [show(c) for c in cands])


# ---------- Quantitative Aptitude ----------

def qa_percent(r):
    p = r.choice([5, 10, 12, 15, 20, 25, 30, 35, 40, 45, 50, 60, 75])
    n = r.randrange(40, 2001, 20)
    ans = p * n / 100
    o, i = numeric(r, ans, max(1, ans // 10))
    return f"What is {p}% of {fmt(n)}?", o, i, "easy" if p in (10, 20, 25, 50) else "medium"


def qa_profit(r):
    pct = r.choice([5, 10, 15, 20, 25, 30, 40])
    cp = r.randrange(200, 5001, 100)
    sp = cp * (100 + pct) // 100
    o, i = numeric(r, pct, 5, "%")
    return f"An article bought for ₹{fmt(cp)} is sold for ₹{fmt(sp)}. What is the profit percentage?", o, i, "medium"


def qa_ratio(r):
    a, b = r.sample(range(1, 10), 2)
    total = (a + b) * r.randrange(50, 1001, 10)
    ans = total * b // (a + b)
    o, i = numeric(r, ans, total // (a + b), prefix="₹")
    return f"₹{fmt(total)} is divided between A and B in the ratio {a}:{b}. What is B's share?", o, i, "easy"


def qa_speed(r):
    t = r.randint(2, 9)
    v = r.randrange(30, 121, 5)
    o, i = numeric(r, v, 5, " km/h")
    return f"A train covers {fmt(v * t)} km in {t} hours. What is its average speed?", o, i, "easy"


def qa_work(r):
    a, b = r.choice([(12, 24), (10, 15), (20, 30), (6, 12), (15, 30), (18, 36), (24, 40), (30, 60), (8, 24), (21, 42), (40, 60), (12, 36)])
    k = r.randint(1, 6)
    a, b = a * k, b * k
    ans = a * b / (a + b)
    o, i = numeric(r, ans, max(1, ans // 4), " days")
    return f"A can finish a job in {a} days and B in {b} days. Working together, how long will they take?", o, i, "hard"


# ---------- Algebra ----------

def alg_linear(r):
    x = r.choice([n for n in range(-10, 21) if n != 0])
    a, b = r.randint(2, 12), r.randint(-30, 30)
    c = a * x + b
    sign = "+" if b >= 0 else "−"
    o, i = numeric(r, x, 1) if x > 0 else pack(r, str(x), [str(x + 1), str(-x), str(x - 1), str(x + 2)])
    return f"Solve for x: {a}x {sign} {abs(b)} = {c}", o, i, "easy" if abs(b) < 10 else "medium"


def alg_quadratic(r):
    r1, r2 = sorted(r.sample(range(1, 16), 2))
    s, p = r1 + r2, r1 * r2
    show = lambda a, b: f"x = {a} and x = {b}"  # noqa: E731
    o, i = pack(r, show(r1, r2), [show(-r2, -r1), show(r1, r2 + 1), show(r1 - 1, r2), show(1, p)])
    return f"What are the roots of x² − {s}x + {p} = 0?", o, i, "hard" if p > 60 else "medium"


def alg_simultaneous(r):
    x, y = r.randint(5, 60), r.randint(1, 40)
    if x == y:
        x += 1
    o, i = numeric(r, x, 2)
    return f"If x + y = {x + y} and x − y = {x - y}, what is the value of x?", o, i, "medium"


def alg_ap(r):
    a, d, n = r.randint(1, 30), r.randint(2, 15), r.randint(8, 40)
    ans = a + (n - 1) * d
    o, i = numeric(r, ans, d)
    return f"What is term number {n} of the arithmetic progression {a}, {a + d}, {a + 2 * d}, …?", o, i, "medium"


def alg_power(r):
    a, n = r.randint(2, 12), r.randint(2, 5)
    ans = a**n
    o, i = numeric(r, ans, a)
    return f"What is the value of {a}^{n}?", o, i, "easy"


# ---------- Geometry & Mensuration ----------

def geo_rect(r):
    l, w = r.randint(4, 120), r.randint(3, 80)
    o, i = numeric(r, l * w, l, " m²")
    return f"A rectangular plot measures {l} m by {w} m. What is its area?", o, i, "easy"


def geo_triangle(r):
    b, h = r.randrange(4, 101, 2), r.randint(3, 60)
    o, i = numeric(r, b * h / 2, h, " cm²")
    return f"A triangle has base {b} cm and height {h} cm. What is its area?", o, i, "easy"


def geo_circle(r):
    rad = 7 * r.randint(1, 15)
    if r.random() < 0.5:
        ans = Fraction(22, 7) * rad * rad
        o, i = numeric(r, float(ans), 22 * rad / 7, " cm²")
        return f"What is the area of a circle of radius {rad} cm? (Use π = 22/7)", o, i, "medium"
    ans = Fraction(44, 7) * rad
    o, i = numeric(r, float(ans), 22, " cm")
    return f"What is the circumference of a circle of radius {rad} cm? (Use π = 22/7)", o, i, "easy"


def geo_hypotenuse(r):
    a, b, c = r.choice([(3, 4, 5), (5, 12, 13), (8, 15, 17), (7, 24, 25), (20, 21, 29), (9, 40, 41)])
    k = r.randint(1, 12)
    o, i = numeric(r, c * k, k, " cm")
    return f"A right-angled triangle has legs of {a * k} cm and {b * k} cm. What is the hypotenuse?", o, i, "medium"


def geo_cuboid(r):
    l, w, h = r.randint(2, 30), r.randint(2, 25), r.randint(2, 20)
    if r.random() < 0.5:
        o, i = numeric(r, l * w * h, l * w, " cm³")
        return f"What is the volume of a cuboid measuring {l} cm × {w} cm × {h} cm?", o, i, "medium"
    ans = 2 * (l * w + w * h + h * l)
    o, i = numeric(r, ans, l * w, " cm²")
    return f"What is the total surface area of a cuboid measuring {l} cm × {w} cm × {h} cm?", o, i, "hard"


# ---------- Probability & Statistics ----------

def pst_mean(r):
    nums = [r.randint(2, 99) for _ in range(4)]
    last = r.randint(2, 99)
    while (sum(nums) + last) % 5:
        last += 1
    nums.append(last)
    ans = sum(nums) / 5
    o, i = numeric(r, ans, 2)
    return f"What is the mean of {', '.join(map(str, nums))}?", o, i, "easy"


def pst_median(r):
    nums = r.sample(range(1, 100), 7)
    ans = sorted(nums)[3]
    o, i = pack(r, str(ans), [str(nums[3]), str(sorted(nums)[2]), str(sorted(nums)[4]), str(round(sum(nums) / 7))])
    return f"What is the median of {', '.join(map(str, nums))}?", o, i, "medium"


def pst_range(r):
    nums = r.sample(range(1, 200), 6)
    ans = max(nums) - min(nums)
    o, i = numeric(r, ans, 3)
    return f"What is the range of the data set {', '.join(map(str, nums))}?", o, i, "easy"


def pst_dice(r):
    s = r.randint(2, 12)
    ways = 6 - abs(7 - s)
    ans = Fraction(ways, 36)
    o, i = pack(r, frac(ans), [frac(Fraction(ways + 1, 36)), frac(Fraction(max(ways - 1, 1), 36)) if ways > 1 else "0", frac(Fraction(ways, 12)), frac(Fraction(1, 6))])
    return f"Two fair dice are rolled. What is the probability that the sum is {s}?", o, i, "medium"


def pst_coin(r):
    n = r.randint(2, 10)
    k = r.randint(0, n)
    ans = Fraction(comb(n, k), 2**n)
    o, i = pack(r, frac(ans), [frac(Fraction(1, 2**n)), frac(Fraction(k, n)) if n else "1", frac(Fraction(comb(n, k), 2 ** (n + 1))), frac(Fraction(1, 2))])
    return f"A fair coin is tossed {n} times. What is the probability of getting exactly {k} heads?", o, i, "hard"


# ---------- Physics ----------

def phy_force(r):
    m, a = r.randint(2, 200), r.randint(1, 20)
    o, i = numeric(r, m * a, m, " N")
    return f"A body of mass {m} kg accelerates at {a} m/s². What net force acts on it?", o, i, "easy"


def phy_velocity(r):
    u, a, t = r.randint(0, 30), r.randint(1, 10), r.randint(2, 20)
    o, i = numeric(r, u + a * t, a, " m/s")
    return f"A car moving at {u} m/s accelerates uniformly at {a} m/s² for {t} s. What is its final velocity?", o, i, "medium"


def phy_ke(r):
    m, v = r.randrange(2, 101, 2), r.randint(2, 40)
    ans = m * v * v / 2
    o, i = numeric(r, ans, m * v / 2, " J")
    return f"What is the kinetic energy of a {m} kg object moving at {v} m/s?", o, i, "medium"


def phy_ohm(r):
    res, cur = r.randint(2, 500), r.randint(1, 12)
    o, i = numeric(r, res * cur, res, " V")
    return f"A {res} Ω resistor carries a current of {cur} A. What is the voltage across it?", o, i, "easy"


def phy_distance(r):
    u, a, t = r.randint(0, 20), r.randrange(2, 13, 2), r.randint(2, 15)
    ans = u * t + a * t * t / 2
    o, i = numeric(r, ans, a * t, " m")
    return f"A body starts at {u} m/s and accelerates at {a} m/s² for {t} s. How far does it travel?", o, i, "hard"


def phy_pe(r):
    m, h = r.randint(1, 120), r.randint(2, 80)
    o, i = numeric(r, m * 10 * h, m * 10, " J")
    return f"A {m} kg mass is raised {h} m. What potential energy does it gain? (g = 10 m/s²)", o, i, "medium"


# ---------- Chemistry ----------

COMPOUNDS = [("water (H₂O)", 18), ("carbon dioxide (CO₂)", 44), ("sodium hydroxide (NaOH)", 40),
             ("calcium carbonate (CaCO₃)", 100), ("glucose (C₆H₁₂O₆)", 180), ("sulphuric acid (H₂SO₄)", 98),
             ("ammonia (NH₃)", 17), ("oxygen gas (O₂)", 32), ("methane (CH₄)", 16), ("nitric acid (HNO₃)", 63)]


def che_moles(r):
    name, mm = r.choice(COMPOUNDS)
    n = r.choice([0.25, 0.5, 1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10])
    o, i = numeric(r, n, 0.5, " mol")
    return f"How many moles are present in {fmt(mm * n)} g of {name}? (Molar mass = {mm} g/mol)", o, i, "medium"


def che_molarity(r):
    n = r.choice([0.1, 0.2, 0.25, 0.5, 1, 1.5, 2, 3])
    v = r.choice([0.25, 0.5, 1, 2, 4])
    ans = n / v
    o, i = numeric(r, ans, max(0.1, ans / 2), " M")
    return f"{fmt(n)} mol of solute is dissolved to make {fmt(v)} L of solution. What is its molarity?", o, i, "medium"


def che_dilution(r):
    m1 = r.choice([0.5, 1, 2, 3, 4, 5, 6])
    v1 = r.randrange(10, 201, 10)
    factor = r.choice([2, 4, 5, 10])
    v2 = v1 * factor
    o, i = numeric(r, m1 / factor, m1 / factor / 2 if m1 / factor > 0.2 else 0.05, " M")
    return f"{v1} mL of a {fmt(m1)} M solution is diluted to {v2} mL. What is the new molarity?", o, i, "hard"


def che_ph(r):
    # Small parameter space on purpose: the generator retries other templates once these are used.
    n = r.randint(1, 6)
    sup = str(n).translate(str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹"))
    if r.random() < 0.5:
        o, i = pack(r, str(n), [str(n + 1), str(14 - n), str(n - 1) if n > 1 else "7", str(n + 2)])
        return f"What is the pH of a 1 × 10⁻{sup} M solution of hydrochloric acid?", o, i, "medium"
    o, i = pack(r, str(14 - n), [str(n), str(15 - n), "7", str(13 - n)])
    return f"What is the pH of a 1 × 10⁻{sup} M sodium hydroxide solution at 25 °C?", o, i, "hard"


def che_mass_from_moles(r):
    name, mm = r.choice(COMPOUNDS)
    n = r.randint(2, 25)
    o, i = numeric(r, mm * n, mm, " g")
    return f"What is the mass of {n} mol of {name}? (Molar mass = {mm} g/mol)", o, i, "easy"


# ---------- Logical Reasoning ----------

WORDS = ["EXAM", "PAPER", "VAULT", "TRUST", "CODE", "SECURE", "AUDIT", "CENTRE", "SHIELD", "TOKEN",
         "LEDGER", "CIPHER", "SIGNAL", "MATRIX", "VECTOR", "BRIDGE", "GARDEN", "PLANET", "ROCKET", "SILVER",
         "WINTER", "MARKET", "STREAM", "CASTLE", "FOREST", "PENCIL", "CAMERA", "BOTTLE", "WINDOW", "SCHOOL"]


def _shift(word: str, k: int) -> str:
    up = string.ascii_uppercase
    return "".join(up[(up.index(c) + k) % 26] for c in word)


def lr_arith_series(r):
    a, d = r.randint(1, 60), r.randint(2, 19)
    seq = [a + d * j for j in range(5)]
    o, i = numeric(r, a + 5 * d, d)
    return f"Find the next number in the series: {', '.join(map(str, seq))}, ?", o, i, "easy"


def lr_geo_series(r):
    a, q = r.randint(1, 12), r.choice([2, 3, 4, 5])
    seq = [a * q**j for j in range(4)]
    o, i = numeric(r, a * q**4, a * q**3)
    return f"Find the next number in the series: {', '.join(map(str, seq))}, ?", o, i, "medium"


def lr_square_series(r):
    start, c = r.randint(1, 15), r.randint(-5, 20)
    seq = [(start + j) ** 2 + c for j in range(5)]
    o, i = numeric(r, (start + 5) ** 2 + c, 2 * (start + 5))
    return f"Find the next number in the series: {', '.join(map(str, seq))}, ?", o, i, "hard"


def lr_coding(r):
    word, k = r.choice(WORDS), r.randint(1, 6)
    o, i = pack(r, _shift(word, k), [_shift(word, k + 1), _shift(word, k - 1), _shift(word, -k), _shift(word[::-1], k)])
    example = r.choice([w for w in WORDS if w != word])
    return (f"In a code language, {example} is written as {_shift(example, k)}. How is {word} written in that code?",
            o, i, "medium")


# ---------- Data Interpretation ----------

def di_increase(r):
    a = r.randrange(200, 5001, 50)
    pct = r.choice([5, 10, 12, 15, 20, 25, 30, 40, 50, 60, 75])
    while a * pct % 100:
        a += 50
    b = a * (100 + pct) // 100
    o, i = numeric(r, pct, 5, "%")
    return f"Sales rose from {fmt(a)} units to {fmt(b)} units. What is the percentage increase?", o, i, "easy"


def di_average(r):
    rev = [r.randint(80, 900) for _ in range(3)]
    last = r.randint(80, 900)
    while (sum(rev) + last) % 4:
        last += 1
    rev.append(last)
    ans = sum(rev) / 4
    o, i = numeric(r, ans, 10)
    rows = ", ".join(f"{y}: {v}" for y, v in zip((2021, 2022, 2023, 2024), rev))
    return f"A firm's revenue (₹ crore) was {rows}. What was the average annual revenue?", o, i, "medium"


def di_share(r):
    total = r.randrange(200, 10001, 100)
    pct = r.choice([10, 15, 20, 25, 30, 35, 40, 45, 60])
    o, i = numeric(r, total * pct / 100, total // 20)
    return f"Out of {fmt(total)} candidates, {pct}% chose Science. How many chose Science?", o, i, "easy"


def di_growth(r):
    years = [2020, 2021, 2022, 2023, 2024]
    while True:
        vals = [r.randrange(100, 1000, 10) for _ in years]
        growth = [(vals[j + 1] - vals[j]) / vals[j] for j in range(4)]
        best = max(growth)
        if growth.count(best) == 1 and best > 0:
            break
    ans = str(years[growth.index(best) + 1])
    others = [str(y) for y in years[1:] if str(y) != ans]
    o, i = pack(r, ans, others)
    rows = ", ".join(f"{y}: {v}" for y, v in zip(years, vals))
    return f"Units produced were {rows}. In which year was the percentage growth over the previous year highest?", o, i, "hard"


# ---------- Computer Science ----------

def cs_bin(r):
    n = r.randint(5, 1023)
    o, i = numeric(r, n, 1 if n < 8 else 2)
    return f"What is the decimal value of the binary number {n:b}?", o, i, "easy" if n < 64 else "medium"


def cs_hex(r):
    n = r.randint(16, 4095)
    o, i = pack(r, f"{n:X}", [f"{n + 1:X}", f"{n + 16:X}", f"{n:o}", f"{max(n - 16, 1):X}"])
    return f"What is the decimal number {n} written in hexadecimal?", o, i, "medium"


def cs_bits(r):
    n = r.randint(2, 4096)
    unit = r.choice(["bytes", "kilobytes (1 KB = 1024 bytes)"])
    ans = n * 8 if unit == "bytes" else n * 1024 * 8
    o, i = numeric(r, ans, ans / 8)
    return f"How many bits are there in {fmt(n)} {unit}?", o, i, "easy" if unit == "bytes" else "medium"


def cs_binary_search(r):
    n = r.randint(10, 1_000_000)
    ans = floor(log2(n)) + 1
    o, i = numeric(r, ans, 1)
    return f"What is the maximum number of comparisons binary search needs on a sorted array of {fmt(n)} elements?", o, i, "hard"


def cs_bitwise(r):
    a, b = r.randint(1, 255), r.randint(1, 255)
    op = r.choice(["AND", "OR", "XOR"])
    ans = {"AND": a & b, "OR": a | b, "XOR": a ^ b}[op]
    alts = [a & b, a | b, a ^ b, a + b, abs(a - b)]
    o, i = pack(r, str(ans), [str(v) for v in alts])
    return f"What is the result of {a} {op} {b} (bitwise, decimal)?", o, i, "hard"


# ---------- Financial Literacy ----------

def fin_si(r):
    p, rate, t = r.randrange(1000, 100001, 500), r.choice([4, 5, 6, 7, 8, 9, 10, 12]), r.randint(1, 10)
    ans = p * rate * t / 100
    o, i = numeric(r, ans, p * rate / 100, prefix="₹")
    return f"What is the simple interest on ₹{fmt(p)} at {rate}% per annum for {t} years?", o, i, "easy"


def fin_ci(r):
    p, rate = r.randrange(1000, 50001, 1000), r.choice([5, 10, 15, 20])
    ans = round(p * (1 + rate / 100) ** 2 - p, 2)
    o, i = numeric(r, ans, p * rate / 100, prefix="₹")
    return f"What is the compound interest on ₹{fmt(p)} at {rate}% per annum for 2 years, compounded annually?", o, i, "hard"


def fin_discount(r):
    m, d = r.randrange(200, 50001, 100), r.choice([5, 10, 15, 20, 25, 30, 40, 50])
    ans = m * (100 - d) / 100
    o, i = numeric(r, ans, m * d / 200, prefix="₹")
    return f"An item marked at ₹{fmt(m)} is sold at a {d}% discount. What is the selling price?", o, i, "easy"


def fin_gst(r):
    p, g = r.randrange(100, 100001, 100), r.choice([5, 12, 18, 28])
    ans = p * (100 + g) / 100
    o, i = numeric(r, ans, p * g / 200, prefix="₹")
    return f"What is the final price of a ₹{fmt(p)} item after adding {g}% GST?", o, i, "medium"


TOPICS = [
    ("QA", "Quantitative Aptitude", "Percentages, ratios, speed and work", [qa_percent, qa_profit, qa_ratio, qa_speed, qa_work]),
    ("ALG", "Algebra", "Equations, progressions and powers", [alg_linear, alg_quadratic, alg_simultaneous, alg_ap, alg_power]),
    ("GEO", "Geometry & Mensuration", "Areas, volumes and right triangles", [geo_rect, geo_triangle, geo_circle, geo_hypotenuse, geo_cuboid]),
    ("PST", "Probability & Statistics", "Averages, spread and chance", [pst_mean, pst_median, pst_range, pst_dice, pst_coin]),
    ("PHY", "Physics", "Mechanics and electricity", [phy_force, phy_velocity, phy_ke, phy_ohm, phy_distance, phy_pe]),
    ("CHE", "Chemistry", "Moles, solutions and pH", [che_moles, che_molarity, che_dilution, che_ph, che_mass_from_moles]),
    ("LR", "Logical Reasoning", "Series and coding–decoding", [lr_arith_series, lr_geo_series, lr_square_series, lr_coding]),
    ("DI", "Data Interpretation", "Tables, growth and shares", [di_increase, di_average, di_share, di_growth]),
    ("CS", "Computer Science", "Number systems, bits and algorithms", [cs_bin, cs_hex, cs_bits, cs_binary_search, cs_bitwise]),
    ("FIN", "Financial Literacy", "Interest, discounts and tax", [fin_si, fin_ci, fin_discount, fin_gst]),
]
