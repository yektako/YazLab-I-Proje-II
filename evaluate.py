# evaluate.py
"""ClickHouse'taki koşu verilerinden değerlendirme raporu üretir.

Kullanım (proje kök dizininde):
    python evaluate.py
    python evaluate.py --run-id s1_fixed_01 s1_adaptive_01

Çıktılar reports/ klasörüne yazılır: summary.csv, summary.md ve matplotlib
kuruluysa dört PNG grafik.
"""
import argparse
import csv
import json
import sys
import urllib.error
import urllib.request
from collections import defaultdict, namedtuple
from datetime import datetime
from pathlib import Path

CLICKHOUSE_URL = "http://127.0.0.1:8123/"
REPORT_DIR = Path(__file__).resolve().parent / "reports"

WINDOW_SECONDS = 10

# Koşu sürerken her 10 saniyelik pencerede kayıt olur. Aynı RUN_ID içinde bu
# kadar boşluk varsa simülasyon yeniden başlatılmıştır ve ayrı koşu sayılır.
NEW_RUN_GAP_SECONDS = 30

# Aynı senaryonun en uzun koşusunun bu oranından kısa koşular için uyarı verilir
SHORT_RUN_RATIO = 0.7

BASELINE = "fixed"
CANDIDATE = "adaptive"
CONTROLLER_NAMES = {BASELINE: "Sabit zamanlı", CANDIDATE: "Adaptif"}
CONTROLLER_COLORS = {BASELINE: "#FF9830", CANDIDATE: "#5794F2"}
SCENARIO_NAMES = {
    0: "Senaryosuz",
    1: "Senaryo 1: Rastgele trafik",
    2: "Senaryo 2: Yan yollardan yoğun katılım",
    3: "Senaryo 3: Kuzey/güney yoğun trafik",
}

# lower_is_better=None: veri hattı ölçüsü, kontrolcü karşılaştırmasına girmez
Metric = namedtuple("Metric", "key label decimals lower_is_better")
METRICS = [
    Metric("avg_queue_length", "Kuyruk (araç)", 2, True),
    Metric("avg_waiting_time_s", "Bekleme (sn/araç)", 2, True),
    Metric("avg_speed_mps", "Hız (m/s)", 2, False),
    Metric("avg_occupancy_pct", "Doluluk (%)", 2, True),
    Metric("total_co2_kg", "CO2 (kg)", 2, True),
    Metric("total_throughput", "Throughput (araç)", 0, False),
    Metric("avg_latency_ms", "Gecikme (ms)", 0, None),
    Metric("records_per_second", "Kayıt/sn", 2, None),
]
COMPARED_METRICS = [metric for metric in METRICS if metric.lower_is_better is not None]

# (ölçüt, dosya adı, başlık, birim)
CHARTS = [
    ("avg_waiting_time_s", "bekleme_suresi.png", "Ortalama bekleme süresi", "saniye / araç"),
    ("avg_queue_length", "kuyruk_uzunlugu.png", "Ortalama kuyruk uzunluğu", "araç / kavşak"),
    ("avg_speed_mps", "ortalama_hiz.png", "Ortalama hız", "m/s"),
    ("total_co2_kg", "co2.png", "Koşu başına toplam CO2", "kg"),
]

TRAFFIC_QUERY = """
SELECT
    run_id,
    scenario,
    controller_type,
    toUnixTimestamp(window_start) AS window_ts,
    avg_queue_length,
    avg_waiting_time,
    avg_speed,
    avg_occupancy,
    total_co2,
    total_throughput,
    record_count,
    dateDiff('millisecond', window_end, inserted_at) AS latency_ms
FROM traffic_metrics
"""

DECISIONS_QUERY = """
SELECT
    run_id,
    scenario,
    controller_type,
    count() AS decision_count,
    sum(green_duration) AS green_total
FROM control_decisions
GROUP BY run_id, scenario, controller_type
"""


class ClickHouseError(Exception):
    """ClickHouse'a ulaşılamadı veya sorgu başarısız oldu."""


def fetch_rows(query):
    """Sorguyu çalıştırıp satırları sözlük listesi olarak döndürür."""
    # Sistemde tanımlı bir proxy varsa yerel adres için devreye girmesin
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    body = (query.strip() + "\nFORMAT JSONEachRow").encode("utf-8")
    try:
        with opener.open(CLICKHOUSE_URL, data=body, timeout=30) as response:
            text = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace").strip()
        raise ClickHouseError(f"sorgu hatası (HTTP {exc.code}): {detail[:500]}") from exc
    except OSError as exc:
        raise ClickHouseError(
            f"{CLICKHOUSE_URL} adresine bağlanılamadı ({exc}). "
            "Docker açık mı? Gerekirse: docker compose up -d clickhouse"
        ) from exc
    return [json.loads(line) for line in text.split("\n") if line.strip()]


def scenario_name(scenario):
    return SCENARIO_NAMES.get(scenario, f"Senaryo {scenario}")


def controller_name(controller):
    return CONTROLLER_NAMES.get(controller, controller)


def controller_rank(controller):
    """Önce fixed, sonra adaptive, ardından varsa diğerleri."""
    known = [BASELINE, CANDIDATE]
    return (known.index(controller) if controller in known else len(known), controller)


def change_key(metric):
    return metric.key + "_change_pct"


def mean(values):
    values = [value for value in values if value is not None]
    return sum(values) / len(values) if values else None


def weighted_mean(rows, column):
    """Pencereleri kayıt sayısına göre ağırlıklandırır, boş değerleri atlar."""
    total = 0.0
    weight = 0
    for row in rows:
        if row[column] is None:
            continue
        count = int(row["record_count"])
        total += float(row[column]) * count
        weight += count
    return total / weight if weight else None


def percent_change(old, new):
    if old is None or new is None or old == 0:
        return None
    return (new - old) / old * 100


def build_run(run_id, scenario, controller, rows):
    """Tek bir koşunun satırlarından koşu ölçümlerini hesaplar."""
    window_starts = {int(row["window_ts"]) for row in rows}
    records = sum(int(row["record_count"]) for row in rows)
    occupancy = weighted_mean(rows, "avg_occupancy")
    return {
        "run_id": run_id,
        "scenario": scenario,
        "controller_type": controller,
        "start": min(window_starts),
        "windows": len(window_starts),
        "avg_queue_length": weighted_mean(rows, "avg_queue_length"),
        "avg_waiting_time_s": weighted_mean(rows, "avg_waiting_time"),
        "avg_speed_mps": weighted_mean(rows, "avg_speed"),
        "avg_occupancy_pct": None if occupancy is None else occupancy * 100,
        "total_co2_kg": sum(float(row["total_co2"]) for row in rows) / 1_000_000,
        "total_throughput": sum(int(row["total_throughput"]) for row in rows),
        "avg_latency_ms": mean([float(row["latency_ms"]) for row in rows]),
        "records_per_second": records / (len(window_starts) * WINDOW_SECONDS),
    }


def split_runs(rows):
    """Satırları koşulara ayırır; aynı RUN_ID ile yapılan tekrarlar ayrı sayılır."""
    rows_by_key = defaultdict(list)
    for row in rows:
        key = (row["run_id"], int(row["scenario"]), row["controller_type"])
        rows_by_key[key].append(row)

    runs = []
    for (run_id, scenario, controller), run_rows in rows_by_key.items():
        run_rows.sort(key=lambda row: int(row["window_ts"]))
        part = [run_rows[0]]
        for previous, row in zip(run_rows, run_rows[1:]):
            gap = int(row["window_ts"]) - int(previous["window_ts"])
            if gap >= NEW_RUN_GAP_SECONDS:
                runs.append(build_run(run_id, scenario, controller, part))
                part = []
            part.append(row)
        runs.append(build_run(run_id, scenario, controller, part))

    runs.sort(key=lambda run: run["start"])
    return runs


def find_short_runs(runs):
    longest = defaultdict(int)
    for run in runs:
        longest[run["scenario"]] = max(longest[run["scenario"]], run["windows"])
    return [run for run in runs if run["windows"] < SHORT_RUN_RATIO * longest[run["scenario"]]]


def summarize(runs, decisions):
    """Koşuları senaryo ve kontrolcü bazında birleştirir, % değişimi ekler."""
    runs_by_group = defaultdict(list)
    for run in runs:
        runs_by_group[run["scenario"], run["controller_type"]].append(run)

    decision_totals = defaultdict(lambda: [0, 0.0])
    for row in decisions:
        totals = decision_totals[int(row["scenario"]), row["controller_type"]]
        totals[0] += int(row["decision_count"])
        totals[1] += float(row["green_total"])

    summary = []
    groups = sorted(runs_by_group, key=lambda group: (group[0], controller_rank(group[1])))
    for scenario, controller in groups:
        group_runs = runs_by_group[scenario, controller]
        entry = {
            "scenario": scenario,
            "controller_type": controller,
            "run_count": len(group_runs),
        }
        for metric in METRICS:
            entry[metric.key] = mean([run[metric.key] for run in group_runs])
        decision_count, green_total = decision_totals[scenario, controller]
        entry["decisions_per_run"] = decision_count / len(group_runs)
        entry["avg_green_duration"] = green_total / decision_count if decision_count else None
        summary.append(entry)

    baselines = {
        entry["scenario"]: entry for entry in summary if entry["controller_type"] == BASELINE
    }
    for entry in summary:
        baseline = baselines.get(entry["scenario"])
        comparable = entry["controller_type"] == CANDIDATE and baseline is not None
        for metric in COMPARED_METRICS:
            entry[change_key(metric)] = (
                percent_change(baseline[metric.key], entry[metric.key]) if comparable else None
            )
    return summary


def csv_value(value):
    return round(value, 4) if isinstance(value, float) else value


def write_csv(summary):
    columns = ["scenario", "controller_type", "run_count"]
    columns += [metric.key for metric in METRICS]
    columns += ["decisions_per_run", "avg_green_duration"]
    columns += [change_key(metric) for metric in COMPARED_METRICS]

    with (REPORT_DIR / "summary.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        for entry in summary:
            writer.writerow({column: csv_value(entry[column]) for column in columns})


def format_value(value, decimals):
    return "-" if value is None else f"{value:.{decimals}f}"


def format_change(change):
    return "-" if change is None else f"{change:+.1f}"


def format_time(timestamp):
    return f"{datetime.fromtimestamp(timestamp):%d.%m.%Y %H:%M}"


def verdict(change, lower_is_better):
    if change is None:
        return "-"
    if abs(change) < 0.05:
        return "değişmedi"
    return "iyileşti" if (change < 0) == lower_is_better else "kötüleşti"


def markdown_table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "|" + " --- |" * len(headers)]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return lines + [""]


def write_markdown(summary, runs, short_runs, charts):
    lines = [
        "# Trafik kontrolü değerlendirme raporu",
        "",
        f"Oluşturulma zamanı: {datetime.now():%d.%m.%Y %H:%M}",
        "",
        "## Özet",
        "",
    ]
    lines += markdown_table(
        ["Senaryo", "Kontrolcü", "Koşu"] + [metric.label for metric in METRICS],
        [
            [
                scenario_name(entry["scenario"]),
                controller_name(entry["controller_type"]),
                str(entry["run_count"]),
            ]
            + [format_value(entry[metric.key], metric.decimals) for metric in METRICS]
            for entry in summary
        ],
    )
    lines += [
        "- Kuyruk, bekleme, hız ve doluluk kavşak başına ortalamadır.",
        "- CO2 ve throughput bir koşunun toplamıdır; birden çok koşu varsa ortalaması alınır.",
        "- Gecikme, 10 saniyelik pencerenin bitişi ile ClickHouse'a yazılması arasındaki süredir.",
        "- Gecikme ve kayıt/sn veri hattını ölçer, kontrolcü karşılaştırmasına katılmaz.",
        "",
        "## Sabit zamanlı ve adaptif karşılaştırması",
        "",
    ]

    baselines = {
        entry["scenario"]: entry for entry in summary if entry["controller_type"] == BASELINE
    }
    compared = False
    for entry in summary:
        baseline = baselines.get(entry["scenario"])
        if entry["controller_type"] != CANDIDATE or baseline is None:
            continue
        compared = True
        lines += [f"### {scenario_name(entry['scenario'])}", ""]
        lines += markdown_table(
            ["Ölçüt", "Sabit zamanlı", "Adaptif", "% değişim", "Sonuç"],
            [
                [
                    metric.label,
                    format_value(baseline[metric.key], metric.decimals),
                    format_value(entry[metric.key], metric.decimals),
                    format_change(entry[change_key(metric)]),
                    verdict(entry[change_key(metric)], metric.lower_is_better),
                ]
                for metric in COMPARED_METRICS
            ],
        )
    if not compared:
        lines += [
            "Aynı senaryoda hem `fixed` hem `adaptive` koşu bulunmadığı için karşılaştırma "
            "yapılmadı. Özet tablosu baz rapordur.",
            "",
        ]

    if charts:
        lines += ["## Grafikler", ""]
        for title, filename in charts:
            lines += [f"![{title}]({filename})", ""]

    lines += ["## Kontrol kararları", ""]
    decided = [entry for entry in summary if entry["decisions_per_run"]]
    if decided:
        lines += markdown_table(
            ["Senaryo", "Kontrolcü", "Koşu başına karar", "Ortalama yeşil süre (adım)"],
            [
                [
                    scenario_name(entry["scenario"]),
                    controller_name(entry["controller_type"]),
                    format_value(entry["decisions_per_run"], 1),
                    format_value(entry["avg_green_duration"], 1),
                ]
                for entry in decided
            ],
        )
    else:
        lines += ["`control_decisions` tablosunda bu koşulara ait karar yok.", ""]

    lines += ["## Rapora giren koşular", ""]
    lines += markdown_table(
        ["RUN_ID", "Senaryo", "Kontrolcü", "Başlangıç", "Pencere sayısı"],
        [
            [
                run["run_id"],
                str(run["scenario"]),
                controller_name(run["controller_type"]),
                format_time(run["start"]),
                str(run["windows"]) + (" (kısa)" if run in short_runs else ""),
            ]
            for run in runs
        ],
    )
    if short_runs:
        lines += [
            "\"Kısa\" işaretli koşular yarıda kesildiyse CO2 ve throughput ortalamasını bozar. "
            "`--run-id` ile yalnızca tam koşuları seçebilirsin.",
            "",
        ]

    (REPORT_DIR / "summary.md").write_text("\n".join(lines), encoding="utf-8")


def save_charts(summary):
    """Grafikleri kaydeder, (başlık, dosya adı) listesini döndürür."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("Uyarı: matplotlib kurulu değil, PNG grafikler atlandı. Kurmak için: pip install matplotlib")
        return []

    entries = {(entry["scenario"], entry["controller_type"]): entry for entry in summary}
    scenarios = sorted({scenario for scenario, _ in entries})
    controllers = sorted({controller for _, controller in entries}, key=controller_rank)
    width = min(0.8 / len(controllers), 0.35)

    charts = []
    for key, filename, title, unit in CHARTS:
        figure, axes = plt.subplots(figsize=(9, 5))
        for index, controller in enumerate(controllers):
            offset = (index - (len(controllers) - 1) / 2) * width
            positions = []
            heights = []
            for position, scenario in enumerate(scenarios):
                entry = entries.get((scenario, controller))
                if entry is not None and entry[key] is not None:
                    positions.append(position + offset)
                    heights.append(entry[key])
            if not heights:
                continue
            bars = axes.bar(
                positions,
                heights,
                width * 0.9,
                label=controller_name(controller),
                color=CONTROLLER_COLORS.get(controller),
            )
            axes.bar_label(bars, fmt="%.2f", padding=3, fontsize=9)

        if not axes.patches:
            plt.close(figure)
            continue

        axes.set_title(title)
        axes.set_ylabel(unit)
        axes.set_xlim(-0.6, len(scenarios) - 0.4)
        axes.set_xticks(range(len(scenarios)))
        axes.set_xticklabels([scenario_name(scenario).replace(": ", "\n") for scenario in scenarios])
        axes.margins(y=0.15)
        axes.grid(axis="y", alpha=0.3)
        axes.set_axisbelow(True)
        axes.legend()
        figure.tight_layout()
        figure.savefig(REPORT_DIR / filename, dpi=300)
        plt.close(figure)
        charts.append((title, filename))
    return charts


def main():
    parser = argparse.ArgumentParser(description="Koşu verilerinden reports/ altında özet rapor üretir.")
    parser.add_argument("--run-id", nargs="+", help="Yalnızca bu RUN_ID değerlerini rapora al")
    args = parser.parse_args()

    try:
        rows = fetch_rows(TRAFFIC_QUERY)
    except ClickHouseError as exc:
        sys.exit(f"Hata: {exc}")

    try:
        decisions = fetch_rows(DECISIONS_QUERY)
    except ClickHouseError as exc:
        print(f"Uyarı: control_decisions okunamadı, kararlar rapora eklenmedi: {exc}")
        decisions = []

    if args.run_id:
        rows = [row for row in rows if row["run_id"] in args.run_id]
        decisions = [row for row in decisions if row["run_id"] in args.run_id]
        if not rows:
            sys.exit("Hata: Bu RUN_ID değerleri için traffic_metrics tablosunda kayıt yok.")
    if not rows:
        sys.exit("Hata: traffic_metrics tablosu boş. Önce simülasyonu çalıştır: docker compose up --build")

    runs = split_runs(rows)
    short_runs = find_short_runs(runs)
    for run in short_runs:
        print(
            f"Uyarı: {run['run_id']} ({format_time(run['start'])}) aynı senaryonun en uzun "
            "koşusundan belirgin kısa. Yarıda kesildiyse CO2 ve throughput ortalamasını bozar."
        )
    summary = summarize(runs, decisions)

    REPORT_DIR.mkdir(exist_ok=True)
    try:
        write_csv(summary)
        charts = save_charts(summary)
        write_markdown(summary, runs, short_runs, charts)
    except PermissionError as exc:
        sys.exit(f"Hata: {exc.filename} yazılamadı. Dosya Excel gibi bir programda açıksa kapatıp tekrar dene.")

    print(f"{len(runs)} koşu değerlendirildi. Oluşturulan dosyalar:")
    for filename in ["summary.csv", "summary.md"] + [filename for _, filename in charts]:
        print(f"  reports/{filename}")


if __name__ == "__main__":
    main()
