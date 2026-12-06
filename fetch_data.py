#!/usr/bin/env python3
"""Günlük Tarım-Gıda Panosu veri hazırlayıcı.

Dünya Bankası "Pink Sheet" (aylık, USD/ton) + TCMB EVDS (günlük kur) -> docs/data.json
Kullanım:  EVDS_API_KEY=xxxx python fetch_data.py [--xlsx yerel_dosya.xlsx]
"""
import datetime as dt, io, json, os, re, sys
import requests
from openpyxl import load_workbook

WB_PAGE = "https://www.worldbank.org/en/research/commodity-markets"
EVDS = "https://evds3.tcmb.gov.tr/igmevdsms-dis/"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "data.json")
HDRS = {"User-Agent": "tarim-panosu/1.0 (acik veri, kaynak gosterilir)"}
PERIOD = re.compile(r"^\d{4}M\d{2}$")

# (anahtar, Türkçe ad, Pink Sheet sütun adının başlangıcı)
ITEMS = [
    ("wheat_hrw", "Buğday (ABD HRW)", "Wheat, US HRW"),
    ("wheat_srw", "Buğday (ABD SRW)", "Wheat, US SRW"),
    ("maize", "Mısır", "Maize"),
    ("barley", "Arpa", "Barley"),
    ("rice", "Pirinç (Tayland %5)", "Rice, Thai 5%"),
    ("soybeans", "Soya fasulyesi", "Soybeans"),
    ("sunflower_oil", "Ayçiçek yağı", "Sunflower oil"),
    ("palm_oil", "Palm yağı", "Palm oil"),
    ("sugar", "Şeker (dünya)", "Sugar, world"),
]


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None  # ".." gibi boş değerler


def pct(a, b):
    return round((a / b - 1) * 100, 2) if a and b else None


def get_workbook_source(path=None):
    if path:
        return path
    html = requests.get(WB_PAGE, headers=HDRS, timeout=60).text
    m = re.search(r'https://thedocs\.worldbank\.org[^"\')\s]*CMO-Historical-Data-Monthly\.xlsx', html)
    if not m:
        sys.exit("Dünya Bankası sayfasında aylık fiyat dosyasının bağlantısı bulunamadı.")
    r = requests.get(m.group(0), headers=HDRS, timeout=120)
    r.raise_for_status()
    return io.BytesIO(r.content)


def parse_pink_sheet(src):
    ws = load_workbook(src, read_only=True, data_only=True)["Monthly Prices"]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    is_data = lambda r: r and isinstance(r[0], str) and PERIOD.match(r[0].strip())
    first = next(i for i, r in enumerate(rows) if is_data(r))
    strs = lambda r: sum(isinstance(c, str) and c.strip() != "" for c in r)
    hdr = [r for r in rows[:first] if strs(r) >= 5][-2:]
    unit_row = max(hdr, key=lambda r: sum(isinstance(c, str) and c.strip().startswith("(") for c in r))
    name_row = next(r for r in hdr if r is not unit_row)
    data = [(r[0].strip(), r) for r in rows[first:] if is_data(r)]
    return name_row, unit_row, data


def fetch_fx(key):
    end = dt.date.today()
    f = lambda d: d.strftime("%d-%m-%Y")
    url = (f"{EVDS}series=TP.DK.USD.A-TP.DK.EUR.A&startDate={f(end - dt.timedelta(days=50))}"
           f"&endDate={f(end)}&type=json")
    r = requests.get(url, headers={"key": key, **HDRS}, timeout=60)
    r.raise_for_status()
    rows = []
    for it in r.json().get("items", []):
        u, e = num(it.get("TP_DK_USD_A")), num(it.get("TP_DK_EUR_A"))
        if u and e:  # hafta sonu/tatil günleri boş gelir
            rows.append((dt.datetime.strptime(it["Tarih"], "%d-%m-%Y").date(), u, e))
    if not rows:
        sys.exit("EVDS'den kur verisi gelmedi (API anahtarını kontrol edin).")
    rows.sort()
    last = rows[-1]
    ref = next((x for x in reversed(rows) if x[0] <= last[0] - dt.timedelta(days=30)), rows[0])
    return {"date": last[0].isoformat(), "usd_try": last[1], "eur_try": last[2],
            "usd_30d_pct": pct(last[1], ref[1]), "eur_30d_pct": pct(last[2], ref[2])}


def build(src, fx):
    name_row, unit_row, data = parse_pink_sheet(src)
    periods = [p for p, _ in data]
    found = []
    for key, tr, prefix in ITEMS:
        col = next((i for i, n in enumerate(name_row)
                    if isinstance(n, str) and n.strip().lower().startswith(prefix.lower())), None)
        if col is None:
            print(f"UYARI: '{prefix}' sütunu bulunamadı. Mevcut sütunlar: "
                  f"{[n for n in name_row if isinstance(n, str)]}", file=sys.stderr)
            continue
        k = 1000 if "kg" in str(unit_row[col]) else 1  # $/kg -> $/ton
        vals = {p: num(r[col]) for p, r in data if col < len(r)}
        valid = [p for p in periods if vals.get(p) is not None]
        if not valid:
            continue
        found.append((key, tr, col, k, vals, valid[-1]))
    if not found:
        sys.exit("Hiçbir ürün sütunu bulunamadı.")
    ref = max(f[5] for f in found)  # ürünler arasındaki en güncel ay
    items = []
    for key, tr, col, k, vals, last in found:
        if last != ref:  # farklı aylar sessizce karışmasın
            print(f"UYARI: {tr} için {ref} verisi yok (son: {last}); atlandı.", file=sys.stderr)
            continue
        usd = vals[last]
        prev = vals.get(periods[periods.index(last) - 1])  # yalnızca hemen önceki ay
        items.append({"key": key, "name": tr, "period": last,
                      "usd_per_ton": round(usd * k, 2),
                      "mom_usd_pct": pct(usd, prev),
                      "try_per_ton": round(usd * k * fx["usd_try"])})
    return {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "fx": fx, "items": items}


if __name__ == "__main__":
    path = sys.argv[sys.argv.index("--xlsx") + 1] if "--xlsx" in sys.argv else None
    key = os.environ.get("EVDS_API_KEY") or sys.exit("EVDS_API_KEY ortam değişkeni tanımlı değil.")
    out = build(get_workbook_source(path), fetch_fx(key))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print(f"{len(out['items'])} ürün yazıldı -> {OUT}")
