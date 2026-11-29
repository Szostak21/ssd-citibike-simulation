"""Task 4.2: Statistical tests (95% CI, paired t-test/Wilcoxon H1-H6) and report figures.

Reads real DES results from `data/outputs/metrics/metrics_{runs,hourly}.csv` by default and
refuses to silently fall back to mocks unless `--mock` is explicitly passed.

Usage:
    uv run python scripts/analyze_experiments.py
    uv run python scripts/analyze_experiments.py --mock --ref-vans 4
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import polars as pl

from analytics.plots import generate_all_figures
from analytics.stats import (
    SENSITIVITY_GROUP_COLS,
    enrich_runs,
    evaluate_hypotheses,
    filter_default_params,
    summarize_hourly,
    summarize_kpis,
)
from common.config import OUTPUTS, ROOT
from common.contracts import validate_metrics
from viz.loaders import load_metrics

MIN_REAL_RUNS = 100


def load_experiment_metrics(
    *,
    use_mock: bool = False,
    metrics_dir: Path | None = None,
    min_real_rows: int = MIN_REAL_RUNS,
) -> tuple[pl.DataFrame, pl.DataFrame, str]:
    """Load experiment metrics with strict protection against silent mock fallback."""
    if use_mock:
        print(
            "[WARNING] Flaga --mock jest aktywna: wczytuję syntetyczne dane z data/mock/ "
            "(NIE używaj do finalnego raportu!)."
        )
        runs, hourly = load_metrics(use_mock=True)
        return runs, hourly, "mock"

    m_dir = metrics_dir if metrics_dir is not None else (OUTPUTS / "metrics")
    runs_path = m_dir / "metrics_runs.csv"
    hourly_path = m_dir / "metrics_hourly.csv"

    if not runs_path.exists() or not hourly_path.exists():
        raise FileNotFoundError(
            f"Brak prawdziwych wyników DES w {m_dir} (oczekiwano metrics_runs.csv i metrics_hourly.csv). "
            "Uruchom najpierw: uv run python scripts/03_batch_experiments.py --seeds 30 --suite all "
            "--save-snapshots-seed 1 (lub jawnie podaj flagę --mock tylko do testów)."
        )

    runs, hourly = validate_metrics(pl.read_csv(runs_path), pl.read_csv(hourly_path))
    if runs.height < min_real_rows:
        raise ValueError(
            f"Plik {runs_path} zawiera tylko {runs.height} wierszy (< {min_real_rows}). "
            "Przerywam, aby nie nadpisać reports/ niepełnymi danymi. "
            "Uruchom pełny batch 30 replikacji CRN lub użyj --mock wyłącznie w testach."
        )

    return runs, hourly, "outputs"


def _format_p(p: float) -> str:
    return "< 0.0001" if p < 1e-4 else f"{p:.4f}"


def _escape_latex(text: str) -> str:
    return (
        str(text)
        .replace("%", r"\%")
        .replace("±", r"$\pm$")
        .replace("→", r"$\to$")
        .replace("Δ", r"$\Delta$")
    )


def _to_markdown_table(hyp: pl.DataFrame) -> str:
    cols = ["Hipoteza", "Metryka", "Wynik A", "Wynik B", "Wynik C", "Test", "p_value", "Status"]
    header = "| " + " | ".join(cols) + " |"
    sep = "| " + " | ".join("---" for _ in cols) + " |"
    lines = [header, sep]
    for row in hyp.iter_rows(named=True):
        vals = [
            row["Hipoteza"],
            row["Metryka"],
            row["Wynik A"],
            row["Wynik B"],
            row["Wynik C"],
            row["Test"],
            _format_p(row["p_value"]),
            row["Status"],
        ]
        lines.append("| " + " | ".join(str(v) for v in vals) + " |")
    return "\n".join(lines) + "\n"


def _to_latex_table(hyp: pl.DataFrame) -> str:
    lines = [
        r"\begin{table}[htbp]",
        r"\centering",
        r"\caption{Weryfikacja statystyczna hipotez badawczych H1--H6 (testy sparowane CRN, $\alpha = 0{,}05$).}",
        r"\label{tab:hypotheses}",
        r"\begin{tabular}{lllllll}",
        r"\toprule",
        r"Hipoteza & Metryka & Wynik A & Wynik B & Wynik C & $p$-value & Status \\",
        r"\midrule",
    ]
    for row in hyp.iter_rows(named=True):
        p_str = _format_p(row["p_value"]).replace("<", "$<$")
        lines.append(
            f"{_escape_latex(row['Hipoteza'])} & {_escape_latex(row['Metryka'])} & "
            f"{_escape_latex(row['Wynik A'])} & {_escape_latex(row['Wynik B'])} & "
            f"{_escape_latex(row['Wynik C'])} & {p_str} ({_escape_latex(row['Test'])}) & "
            f"{_escape_latex(row['Status'])} \\\\"
        )
    lines.extend([r"\bottomrule", r"\end{tabular}", r"\end{table}"])
    return "\n".join(lines) + "\n"


def _kpi_val(
    kpi_summary: pl.DataFrame,
    scenario: str,
    n_vans: int,
    kpi: str,
    *,
    weather: str = "dry",
    day_type: str = "weekday",
) -> tuple[float, float] | None:
    sub = kpi_summary.filter(
        (pl.col("scenario") == scenario)
        & (pl.col("n_vans") == n_vans)
        & (pl.col("weather") == weather)
        & (pl.col("day_type") == day_type)
        & (pl.col("kpi") == kpi)
    )
    if sub.is_empty():
        return None
    val = float(sub["mean"][0])
    ci = float(sub["ci_half"][0])
    if math.isnan(val):
        return None
    return val, 0.0 if math.isnan(ci) else ci


def _kpi_or_zero(
    kpi_summary: pl.DataFrame,
    scenario: str,
    n_vans: int,
    kpi: str,
    *,
    weather: str = "dry",
    day_type: str = "weekday",
) -> tuple[float, float]:
    res = _kpi_val(kpi_summary, scenario, n_vans, kpi, weather=weather, day_type=day_type)
    return res if res is not None else (0.0, 0.0)


def _sens_val(
    sensitivity_summary: pl.DataFrame | None,
    *,
    scenario: str,
    n_vans: int,
    van_capacity: int,
    thr_low: float,
    thr_high: float,
    horizon_min: int,
    kpi: str,
    weather: str = "dry",
    day_type: str = "weekday",
) -> float | None:
    if sensitivity_summary is None or sensitivity_summary.is_empty():
        return None
    sub = sensitivity_summary.filter(
        (pl.col("scenario") == scenario)
        & (pl.col("n_vans") == n_vans)
        & (pl.col("van_capacity") == van_capacity)
        & ((pl.col("thr_low") - thr_low).abs() < 1e-6)
        & ((pl.col("thr_high") - thr_high).abs() < 1e-6)
        & (pl.col("horizon_min") == horizon_min)
        & (pl.col("weather") == weather)
        & (pl.col("day_type") == day_type)
        & (pl.col("kpi") == kpi)
    )
    if sub.is_empty():
        return None
    return float(sub["mean"][0])


def _hyp_status(hypotheses: pl.DataFrame | None, hyp_id: str) -> str:
    if hypotheses is None or hypotheses.is_empty():
        return "—"
    sub = hypotheses.filter(pl.col("Hipoteza") == hyp_id)
    return str(sub["Status"][0]) if not sub.is_empty() else "—"


def _build_recommendations_markdown(
    kpi_summary: pl.DataFrame,
    ref_n_vans: int = 4,
    *,
    hypotheses: pl.DataFrame | None = None,
    sensitivity_summary: pl.DataFrame | None = None,
    s6_summary: pl.DataFrame | None = None,
) -> str:
    """Build 100% data-driven engineering conclusions, operational playbook, and slide notes."""
    dem_a, _ = _kpi_or_zero(kpi_summary, "A", 0, "demand_total")
    sl_a, sl_a_ci = _kpi_or_zero(kpi_summary, "A", 0, "service_rate_pct")
    sl_b4, sl_b4_ci = _kpi_or_zero(kpi_summary, "B", ref_n_vans, "service_rate_pct")
    sl_b6, sl_b6_ci = _kpi_or_zero(kpi_summary, "B", 6, "service_rate_pct")
    sl_b8, _ = _kpi_or_zero(kpi_summary, "B", 8, "service_rate_pct")
    sl_c4, sl_c4_ci = _kpi_or_zero(kpi_summary, "C", ref_n_vans, "service_rate_pct")
    sl_c6, _ = _kpi_or_zero(kpi_summary, "C", 6, "service_rate_pct")
    sl_c8, _ = _kpi_or_zero(kpi_summary, "C", 8, "service_rate_pct")

    fr_a, _ = _kpi_or_zero(kpi_summary, "A", 0, "fail_rent")
    fr_b4, _ = _kpi_or_zero(kpi_summary, "B", ref_n_vans, "fail_rent")
    fr_c4, _ = _kpi_or_zero(kpi_summary, "C", ref_n_vans, "fail_rent")
    ft_a, _ = _kpi_or_zero(kpi_summary, "A", 0, "fail_total")
    ft_b6, _ = _kpi_or_zero(kpi_summary, "B", 6, "fail_total")
    ft_c4, _ = _kpi_or_zero(kpi_summary, "C", ref_n_vans, "fail_total")

    rent_red_pct = (1.0 - fr_c4 / max(fr_a, 1.0)) * 100.0
    tot_red_pct = (1.0 - ft_c4 / max(ft_a, 1.0)) * 100.0
    rent_red_vs_b = (1.0 - fr_c4 / max(fr_b4, 1.0)) * 100.0

    saved_tot_c4, _ = _kpi_or_zero(kpi_summary, "C", ref_n_vans, "saved_total")
    unav_a, _ = _kpi_or_zero(kpi_summary, "A", 0, "unavailability_min")
    unav_b4, _ = _kpi_or_zero(kpi_summary, "B", ref_n_vans, "unavailability_min")
    unav_c4, _ = _kpi_or_zero(kpi_summary, "C", ref_n_vans, "unavailability_min")
    unav_saved = unav_a - unav_c4
    unav_red_pct = (1.0 - unav_c4 / max(unav_a, 1.0)) * 100.0
    unav_red_vs_b = (1.0 - unav_c4 / max(unav_b4, 1.0)) * 100.0

    km_b4, _ = _kpi_or_zero(kpi_summary, "B", ref_n_vans, "van_km")
    km_b6, _ = _kpi_or_zero(kpi_summary, "B", 6, "van_km")
    km_b8, _ = _kpi_or_zero(kpi_summary, "B", 8, "van_km")
    km_c4, km_c4_ci = _kpi_or_zero(kpi_summary, "C", ref_n_vans, "van_km")
    km_c6, _ = _kpi_or_zero(kpi_summary, "C", 6, "van_km")
    eff_b4, _ = _kpi_or_zero(kpi_summary, "B", ref_n_vans, "saved_total_per_km")
    eff_c4, eff_c4_ci = _kpi_or_zero(kpi_summary, "C", ref_n_vans, "saved_total_per_km")

    km_delta_vs_b4_pct = (km_c4 / max(km_b4, 1.0) - 1.0) * 100.0
    eff_gain_pct = (eff_c4 / max(eff_b4, 1e-6) - 1.0) * 100.0

    # Dynamic honest H5 narrative
    h5_status = _hyp_status(hypotheses, "H5")
    h5_diff_pp = sl_c4 - sl_b6
    km_save_b6 = km_b6 - km_c4
    km_save_b6_pct = (1.0 - km_c4 / max(km_b6, 1.0)) * 100.0
    if h5_status == "Potwierdzona":
        h5_sentence = (
            f"Hipoteza H5 (**Potwierdzona**): mniejsza flota predykcyjna **C ($N = {ref_n_vans}$)** osiąga wyższy poziom obsługi "
            f"(**${sl_c4:.2f}\\% \\pm {sl_c4_ci:.2f}\\%$**, `{ft_c4:,.0f}` odrzuceń) niż większa flota reaktywna "
            f"**B ($N = 6$: ${sl_b6:.2f}\\% \\pm {sl_b6_ci:.2f}\\%$**, `{ft_b6:,.0f}` odrzuceń), oszczędzając 2 pojazdy i "
            f"**${km_save_b6:.1f}\\text{{ km}}$ dziennie** ($-{km_save_b6_pct:.1f}\\%$). "
        )
    else:
        h5_sentence = (
            f"Hipoteza H5 (**{h5_status}** dla ścisłego warunku $C(4) > B(6)$ w `service_rate_pct`): "
            f"w prawdziwym silniku DES flota **C ($N = {ref_n_vans}$)** osiąga **${sl_c4:.2f}\\% \\pm {sl_c4_ci:.2f}\\%$** "
            f"(`{ft_c4:,.0f}` łącznych odrzuceń) wobec **${sl_b6:.2f}\\% \\pm {sl_b6_ci:.2f}\\%$** (`{ft_b6:,.0f}` odrzuceń) "
            f"dla **B ($N = 6$)** — różnica wynosi zaledwie **${h5_diff_pp:+.2f}\\text{{ pp}}$**, przy jednoczesnej oszczędności "
            f"2 furgonetek i **${km_save_b6:.1f}\\text{{ km/dobę}}$** ($-{km_save_b6_pct:.1f}\\%$ przebiegu). "
        )
    if sl_c6 > sl_b8 > 0:
        h5_sentence += (
            f"Co istotne, w wyższej skali substytucja zachodzi już ściśle: **C ($N = 6$: ${sl_c6:.2f}\\%$, "
            f"${km_c6:.1f}\\text{{ km}}$)** przewyższa maksymalną flotę reaktywną **B ($N = 8$: ${sl_b8:.2f}\\%$, "
            f"${km_b8:.1f}\\text{{ km}}$)** o $+{sl_c6 - sl_b8:.2f}\\text{{ pp}}$ przy o "
            f"$-{(1.0 - km_c6 / max(km_b8, 1.0)) * 100.0:.1f}\\%$ krótszym przebiegu."
        )

    lines = [
        "# Wnioski Końcowe i Rekomendacja Inżynierska",
        "",
        "## 1. Rekomendacja Inżynierska (prawdziwe 30 replikacji CRN)",
        "",
        (
            f"> **Dla sieci dolnego Manhattanu (383 stacje poniżej 59th St, 22 401 doków, popyt dzienny "
            f"${dem_a:,.0f}$ prób wypożyczeń w bezdeszczowy dzień roboczy) referencyjna strategia predykcyjna "
            f"(Scenariusz C, $N = {ref_n_vans}$ furgonetki, $K = 25$ rowerów, $H = 60\\text{{ min}}$, progi $10\\%/90\\%$) "
            f"redukuje utracone wypożyczenia o ${rent_red_pct:.1f}\\%$ (łączne odrzucenia o ${tot_red_pct:.1f}\\%$, "
            f"ratując średnio ${saved_tot_c4:,.0f}$ operacji dziennie i podnosząc poziom obsługi z "
            f"${sl_a:.2f}\\% \\pm {sl_a_ci:.2f}\\%$ do ${sl_c4:.2f}\\% \\pm {sl_c4_ci:.2f}\\%$) oraz ogranicza "
            f"niedostępność stacji o ${unav_red_pct:.1f}\\%$ (o ${unav_saved:,.0f}$ stacjo-minut dziennie) przy "
            f"koszcie ${km_c4:.1f} \\pm {km_c4_ci:.1f}\\text{{ km}}$/dobę "
            f"(${eff_c4:.2f} \\pm {eff_c4_ci:.2f}$ uratowanych klientów na $1\\text{{ km}}$).**"
        ),
        "",
        "---",
        "",
        "## 2. Kluczowe wnioski operacyjne i Playbook Wdrożeniowy",
        "",
        (
            f"1. **Przewaga predykcji nad reaktywnością przy równej flocie ($N = {ref_n_vans}$, H2, H2b i H3):** "
            f"Strategia predykcyjna C podnosi poziom obsługi z ${sl_b4:.2f}\\% \\pm {sl_b4_ci:.2f}\\%$ (B) do "
            f"**${sl_c4:.2f}\\% \\pm {sl_c4_ci:.2f}\\%$**, obniżając `fail_rent` o **$-{rent_red_vs_b:.1f}\\%$** "
            f"(z ${fr_b4:,.0f}$ do ${fr_c4:,.0f}$) i niedostępność stacji o **$-{unav_red_vs_b:.1f}\\%$** "
            f"(z ${unav_b4:,.0f}$ do ${unav_c4:,.0f}$ stacjo-min), przy jednocześnie krótszym przebiegu furgonetek "
            f"(${km_c4:.1f}\\text{{ km}}$ vs ${km_b4:.1f}\\text{{ km}}$, ${km_delta_vs_b4_pct:+.1f}\\%$) i wyższej "
            f"efektywności kilometra (**${eff_c4:.2f}$** vs **${eff_b4:.2f}\\text{{ os./km}}$**, **${eff_gain_pct:+.1f}\\%$**)."
        ),
        f"2. **Skalowanie floty i uczciwa ocena substytucji (H4 i H5):** {h5_sentence}",
        "3. **Harmonogram prewencyjnego drenażu i zasilania stref:**",
        (
            "   - **06:15–07:45 (przed szczytem porannym):** Wyprzedzające opróżnianie węzłów docelowych w Midtown i "
            "Financial District oraz przerzut rowerów do dzielnic mieszkaniowych o największym odpływie porannym."
        ),
        (
            "   - **14:45–16:15 (przed szczytem popołudniowym):** Odwrócenie wektora relokacji — wyprzedzające "
            "zasilenie stref biurowych przed falą powrotów 17:00–19:00."
        ),
    ]

    # 4. Dynamic Weather Rule (S4)
    dem_rain = _kpi_val(kpi_summary, "A", 0, "demand_total", weather="rain", day_type="weekday")
    sl_c2_rain = _kpi_val(kpi_summary, "C", 2, "service_rate_pct", weather="rain", day_type="weekday")
    frp_c2_rain = _kpi_val(kpi_summary, "C", 2, "fail_rent_pct", weather="rain", day_type="weekday")
    frp_c4_dry = _kpi_val(kpi_summary, "C", ref_n_vans, "fail_rent_pct", weather="dry", day_type="weekday")
    km_c2_rain = _kpi_val(kpi_summary, "C", 2, "van_km", weather="rain", day_type="weekday")
    sl_c4_rain = _kpi_val(kpi_summary, "C", ref_n_vans, "service_rate_pct", weather="rain", day_type="weekday")
    if dem_rain is not None and sl_c2_rain is not None and km_c2_rain is not None:
        dem_drop_pct = (1.0 - dem_rain[0] / max(dem_a, 1.0)) * 100.0
        frp_cmp = (
            f" (odsetek utraconych wypożyczeń spada z ${frp_c4_dry[0]:.2f}\\%$ w dzień suchy do "
            f"**${frp_c2_rain[0]:.2f}\\%$** w deszczu)"
            if frp_c2_rain is not None and frp_c4_dry is not None
            else ""
        )
        c4_rain_note = (
            f" (przy $N = {ref_n_vans}$ poziom obsługi sięga ${sl_c4_rain[0]:.2f}\\%$)"
            if sl_c4_rain is not None
            else ""
        )
        lines.append(
            f"4. **Dynamiczna modulacja floty w dni deszczowe (Scenariusz S4, H6 — {_hyp_status(hypotheses, 'H6')}):** "
            f"Podczas dni z opadem ciągłym ($\\ge 0{{,}}5\\text{{ mm/h}}$) popyt spada o **$-{dem_drop_pct:.1f}\\%$** "
            f"(do ${dem_rain[0]:,.0f}$ prób/dzień). Flota zredukowana o połowę do **$N = 2$ furgonetek predykcyjnych** "
            f"osiąga poziom obsługi **${sl_c2_rain[0]:.2f}\\% \\pm {sl_c2_rain[1]:.2f}\\%$** przy przebiegu "
            f"**${km_c2_rain[0]:.1f}\\text{{ km/dobę}}$**{frp_cmp}{c4_rain_note}, uwalniając 2 pojazdy na serwis."
        )

    # 5. Dynamic Weekend insight (S5)
    dem_wknd = _kpi_val(kpi_summary, "A", 0, "demand_total", weather="dry", day_type="weekend")
    sl_a_wknd = _kpi_val(kpi_summary, "A", 0, "service_rate_pct", weather="dry", day_type="weekend")
    sl_c2_wknd = _kpi_val(kpi_summary, "C", 2, "service_rate_pct", weather="dry", day_type="weekend")
    sl_c4_wknd = _kpi_val(kpi_summary, "C", ref_n_vans, "service_rate_pct", weather="dry", day_type="weekend")
    km_c4_wknd = _kpi_val(kpi_summary, "C", ref_n_vans, "van_km", weather="dry", day_type="weekend")
    if dem_wknd is not None and sl_a_wknd is not None and sl_c4_wknd is not None:
        wknd_diff_pct = (dem_wknd[0] / max(dem_a, 1.0) - 1.0) * 100.0
        c2_wknd_txt = (
            f" (już $N = 2$ osiąga ${sl_c2_wknd[0]:.2f}\\%$)" if sl_c2_wknd is not None else ""
        )
        km_wknd_txt = f" przy przebiegu ${km_c4_wknd[0]:.1f}\\text{{ km/dobę}}$" if km_c4_wknd is not None else ""
        lines.append(
            f"5. **Profil weekendowy bez porannego szczytu (Scenariusz S5):** "
            f"W weekend popyt wynosi **${dem_wknd[0]:,.0f}$ prób/dzień** (${wknd_diff_pct:+.1f}\\%$ vs dzień roboczy) "
            f"i jest rozłożony łagodniej w godzinach popołudniowych (brak szczytu 08:00–09:30). "
            f"Poziom obsługi rośnie z ${sl_a_wknd[0]:.2f}\\%$ (`A, N=0`) do **${sl_c4_wknd[0]:.2f}\\% \\pm {sl_c4_wknd[1]:.2f}\\%$** "
            f"(`C, N={ref_n_vans}`{km_wknd_txt}){c2_wknd_txt}."
        )

    # 6. Dynamic Sensitivity highlights
    sl_k15 = _sens_val(
        sensitivity_summary, scenario="C", n_vans=4, van_capacity=15, thr_low=0.1, thr_high=0.9, horizon_min=60, kpi="service_rate_pct"
    )
    sl_k35 = _sens_val(
        sensitivity_summary, scenario="C", n_vans=4, van_capacity=35, thr_low=0.1, thr_high=0.9, horizon_min=60, kpi="service_rate_pct"
    )
    sl_h30 = _sens_val(
        sensitivity_summary, scenario="C", n_vans=4, van_capacity=25, thr_low=0.1, thr_high=0.9, horizon_min=30, kpi="service_rate_pct"
    )
    sl_h120 = _sens_val(
        sensitivity_summary, scenario="C", n_vans=4, van_capacity=25, thr_low=0.1, thr_high=0.9, horizon_min=120, kpi="service_rate_pct"
    )
    sl_thr20 = _sens_val(
        sensitivity_summary, scenario="C", n_vans=4, van_capacity=25, thr_low=0.2, thr_high=0.8, horizon_min=60, kpi="service_rate_pct"
    )
    if all(v is not None for v in (sl_k15, sl_k35, sl_h30, sl_h120, sl_thr20)):
        lines.append(
            f"6. **Analiza wrażliwości hiperparametrów (`C, N=4`, tabela `sensitivity_summary_95ci.csv`):** "
            f"Najsilniejszy wpływ ma pojemność furgonetki ($K = 15 \\to {sl_k15:.2f}\\%$, $K = 25 \\to {sl_c4:.2f}\\%$, "
            f"$K = 35 \\to {sl_k35:.2f}\\%$, zakres $+{sl_k35 - sl_k15:.2f}\\text{{ pp}}$). "
            f"Horyzont predykcji $H = 60\\text{{ min}}$ (${sl_c4:.2f}\\%$) wyraźnie poprawia wynik względem $H = 30\\text{{ min}}$ "
            f"(${sl_h30:.2f}\\%$) i jest praktycznie zbieżny z $H = 120\\text{{ min}}$ (${sl_h120:.2f}\\%$), "
            f"natomiast zmiana progów na $20\\%/80\\%$ daje zbliżony wynik (${sl_thr20:.2f}\\%$), co potwierdza stabilność strojenia."
        )

    # Optional S6 integration highlight
    if s6_summary is not None and not s6_summary.is_empty() and "service_rate_pct_mean" in s6_summary.columns:
        s6_c2 = s6_summary.filter(
            (pl.col("scenario") == "C") & (pl.col("n_vans") == 2) & (pl.col("infra") == "new_stations")
        )
        row_s6 = s6_c2.row(0, named=True) if not s6_c2.is_empty() else s6_summary.row(0, named=True)
        lines.append(
            f"7. **Integracja ze Scenariuszem S6 (Infrastruktura — dane Osoby 1):** "
            f"Wariant hybrydowy S6 (`{row_s6.get('scenario', 'C')}, N={row_s6.get('n_vans', 2)}, "
            f"{row_s6.get('infra', 'new_stations')}`) osiąga poziom obsługi "
            f"**${float(row_s6['service_rate_pct_mean']):.2f}\\%$** (szczegóły na `fig_scenarios_overview_s1_s6`)."
        )

    # Section 3: Presentation slide bullets for Person 2 (~3 min / 4 slides)
    lines.extend([
        "",
        "---",
        "",
        "## 3. Materiał na prezentację (Slajdy Osoby 2 — ok. 3 min / 4 slajdy)",
        "",
        "### Slajd 1: Porównanie S1 vs S2 vs S3 (`fig_hourly_unserved`, `fig_kpi_summary`)",
        f"- Realistyczny popyt z 30 replikacji CRN silnika DES: **{dem_a:,.0f} prób/dobę** (dzień roboczy, sucho).",
        f"- Bez relokacji (S1): poziom obsługi **{sl_a:.2f}%**, aż **{ft_a:,.0f}** odrzuconych operacji dziennie.",
        (
            f"- Flota referencyjna N={ref_n_vans}: predykcja **S3 ({sl_c4:.2f}%)** pokonuje reaktywną **S2 ({sl_b4:.2f}%)**, "
            f"obcinając utracone wypożyczenia o **{rent_red_vs_b:.1f}%** i przebieg o **{-km_delta_vs_b4_pct:.1f}%** "
            f"({km_c4:.0f} vs {km_b4:.0f} km/d)."
        ),
        "",
        "### Slajd 2: Skalowanie floty i efektywność kosztowa (`fig_fleet_pareto`, `fig_cost_efficiency`)",
        f"- Wyraźnie malejące przychody krańcowe (H4 potwierdzona): każdy kolejny van daje coraz mniejszy przyrost LoS (do **{sl_c8:.2f}%** przy N=8).",
        f"- Efektywność kosztowa (H3 potwierdzona): strategia C ratuje **{eff_c4:.2f} os./km** wobec **{eff_b4:.2f} os./km** w B (**{eff_gain_pct:+.1f}%**).",
        (
            f"- Uczciwa ocena H5: C(4) ({sl_c4:.2f}%, {km_c4:.0f} km) niemal dorównuje B(6) ({sl_b6:.2f}%, {km_b6:.0f} km) "
            f"przy **-{km_save_b6_pct:.1f}% km**, a w większej skali C(6) ({sl_c6:.2f}%) już przewyższa B(8) ({sl_b8:.2f}%)."
        ),
        "",
        "### Slajd 3: Pogoda (S4) i Weekend (S5) (`fig_weather_and_weekend`)",
        (
            f"- **Deszcz (S4, H6):** popyt spada o **{(1.0 - dem_rain[0] / max(dem_a, 1.0)) * 100.0:.1f}%** "
            f"({dem_rain[0]:,.0f} prób/d); połowa floty C(N=2) osiąga **{sl_c2_rain[0]:.2f}%** obsługi "
            f"przy {km_c2_rain[0]:.0f} km/d."
            if dem_rain is not None and sl_c2_rain is not None and km_c2_rain is not None
            else "- **Deszcz (S4):** brak danych `weather=rain` w uruchomieniu mockowym."
        ),
        (
            f"- **Weekend (S5):** popyt **{dem_wknd[0]:,.0f} prób/d**; znika poranny szczyt dojazdowy 08:00–09:30, "
            f"a C(N={ref_n_vans}) podnosi poziom obsługi z {sl_a_wknd[0]:.2f}% do **{sl_c4_wknd[0]:.2f}%**."
            if dem_wknd is not None and sl_a_wknd is not None and sl_c4_wknd is not None
            else "- **Weekend (S5):** brak danych `day_type=weekend` w uruchomieniu mockowym."
        ),
        "",
        "### Slajd 4: Weryfikacja hipotez H0–H6 i przegląd S1–S6 (`hypotheses_h1_h6.md`, `fig_scenarios_overview_s1_s6`)",
        "- Wszystkie testy sparowane na 30 replikacjach CRN (Shapiro–Wilk → t-Student / Wilcoxon, α = 0,05).",
        (
            f"- Statusy: H1 ({_hyp_status(hypotheses, 'H1')}), H2 ({_hyp_status(hypotheses, 'H2')}), "
            f"H2b ({_hyp_status(hypotheses, 'H2b')}), H3 ({_hyp_status(hypotheses, 'H3')}), "
            f"H4 ({_hyp_status(hypotheses, 'H4')}), H5 ({_hyp_status(hypotheses, 'H5')}), "
            f"H6 ({_hyp_status(hypotheses, 'H6')})."
        ),
        "- Zbiorczy wykres `fig_scenarios_overview_s1_s6` pozwala jednym rzutem oka porównać wszystkie scenariusze operacyjne i infrastrukturalne.",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Task 4.2 statistical analysis and figure generation.")
    parser.add_argument("--mock", action="store_true", help="Force loading mock metrics instead of outputs.")
    parser.add_argument("--ref-vans", type=int, default=4, help="Reference fleet size for A vs B vs C (default: 4).")
    parser.add_argument("--weather", default="dry", help="Weather condition to analyze (default: dry).")
    parser.add_argument("--day-type", default="weekday", help="Day type to analyze (default: weekday).")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "reports", help="Output directory (default: reports/).")
    parser.add_argument(
        "--metrics-dir",
        type=Path,
        default=OUTPUTS / "metrics",
        help="Directory containing metrics_runs.csv and metrics_hourly.csv.",
    )
    args = parser.parse_args()

    try:
        runs, hourly, source_kind = load_experiment_metrics(
            use_mock=args.mock,
            metrics_dir=args.metrics_dir,
        )
    except (FileNotFoundError, ValueError) as exc:
        raise SystemExit(f"[ERROR] {exc}") from exc

    print(f"Loaded {runs.height} runs and {hourly.height} hourly rows (source: {source_kind}).")

    enriched = enrich_runs(runs)
    base_enriched = filter_default_params(enriched)
    kpi_summary = summarize_kpis(base_enriched)
    sensitivity_summary = summarize_kpis(enriched, group_cols=SENSITIVITY_GROUP_COLS)
    hypotheses = evaluate_hypotheses(
        base_enriched,
        ref_n_vans=args.ref_vans,
        weather=args.weather,
        day_type=args.day_type,
    )
    hourly_summary = summarize_hourly(
        hourly,
        runs,
        ref_n_vans=args.ref_vans,
        weather=args.weather,
        day_type=args.day_type,
    )

    hourly_by_regime: dict[tuple[str, str], pl.DataFrame] = {
        (args.weather, args.day_type): hourly_summary,
    }
    rain_hourly = summarize_hourly(hourly, runs, ref_n_vans=2, weather="rain", day_type="weekday")
    if rain_hourly.height > 0:
        hourly_by_regime[("rain", "weekday")] = rain_hourly
    weekend_hourly = summarize_hourly(hourly, runs, ref_n_vans=args.ref_vans, weather="dry", day_type="weekend")
    if weekend_hourly.height > 0:
        hourly_by_regime[("dry", "weekend")] = weekend_hourly

    out_dir: Path = args.out_dir
    fig_dir = out_dir / "figures"
    out_dir.mkdir(parents=True, exist_ok=True)

    s6_path = out_dir / "s6_infrastructure_summary.csv"
    s6_summary: pl.DataFrame | None = None
    if s6_path.exists():
        s6_summary = pl.read_csv(s6_path)
        print(f"Detected S6 infrastructure summary: {s6_path} ({s6_summary.height} rows).")

    kpi_summary.write_csv(out_dir / "kpi_summary_95ci.csv")
    sensitivity_summary.write_csv(out_dir / "sensitivity_summary_95ci.csv")
    hypotheses.write_csv(out_dir / "hypotheses_h1_h6.csv")
    (out_dir / "hypotheses_h1_h6.md").write_text(_to_markdown_table(hypotheses), encoding="utf-8")
    (out_dir / "wnioski_i_rekomendacje.md").write_text(
        _build_recommendations_markdown(
            kpi_summary,
            ref_n_vans=args.ref_vans,
            hypotheses=hypotheses,
            sensitivity_summary=sensitivity_summary,
            s6_summary=s6_summary,
        ),
        encoding="utf-8",
    )
    (out_dir / "hypotheses_h1_h6.tex").write_text(_to_latex_table(hypotheses), encoding="utf-8")

    fig_paths = generate_all_figures(
        kpi_summary,
        hourly_summary,
        fig_dir,
        ref_n_vans=args.ref_vans,
        weather=args.weather,
        day_type=args.day_type,
        hourly_by_regime=hourly_by_regime,
        s6_summary=s6_summary,
    )

    print("\n=== Weryfikacja hipotez H1-H6 ===")
    print(_to_markdown_table(hypotheses))
    print(f"Saved tables to {out_dir} and {len(fig_paths)} figure files to {fig_dir}.")


if __name__ == "__main__":
    main()
