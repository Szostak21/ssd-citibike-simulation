# TASKS 2 — Osoba 2: Naprawa Analityki + S4 (Deszcz) & S5 (Weekend) + Prawdziwe 30 Replikacji CRN

> **Cel dla Ciebie i Twojego agenta AI:** Wyeliminować krytyczny błąd z PR #9/#10 (wyniki w `reports/` zostały policzone na sztucznych mockach `74k` zamiast prawdziwego silnika DES `~108k`!), naprawić bugi w `src/analytics/stats.py`, dodać brakujący **Scenariusz S5 (Weekend)**, odpalić **prawdziwe 30 replikacji CRN** dla scenariuszy S1–S5 (+ zintegrować S6 z CSV Osoby 1) i wygenerować finalne, w 100% prawdziwe tabele i wykresy do prezentacji i raportu.  
> **Uwaga:** Raportem PDF zajmuje się Osoba 4 — Ty nadpisujesz mockowe tabele/wykresy w `reports/` prawdziwymi danymi z silnika DES.

---

## 1. Gałąź Git i Granica Plików (ZERO konfliktów z Osobą 1 i 3)

- **Utwórz gałąź z aktualnego `main`:**
  ```bash
  git checkout main && git pull origin main
  git checkout -b feature/real-experiments-s1-s6
  ```
- **Pliki, które EDYTUJESZ / TWORZYSZ (Twój wyłączny obszar):**
  - `scripts/03_batch_experiments.py`
  - `src/analytics/stats.py`
  - `src/analytics/plots.py`
  - `scripts/analyze_experiments.py`
  - `tests/test_analytics.py`
  - `reports/kpi_summary_95ci.csv`
  - `reports/sensitivity_summary_95ci.csv` (NOWY)
  - `reports/hypotheses_h1_h6.{csv,md,tex}`
  - `reports/wnioski_i_rekomendacje.md`
  - `reports/figures/fig_hourly_unserved.{png,pdf}`
  - `reports/figures/fig_fleet_pareto.{png,pdf}`
  - `reports/figures/fig_cost_efficiency.{png,pdf}`
  - `reports/figures/fig_kpi_summary.{png,pdf}`
  - `reports/figures/fig_weather_and_weekend.{png,pdf}` (NOWY)
  - `reports/figures/fig_scenarios_overview_s1_s6.{png,pdf}` (NOWY)
- **Pliki, których NIE DOTYKASZ (edytują je Osoba 1 i Osoba 3):**
  - `src/engine/des.py`, `src/common/contracts.py`, `src/common/scenarios.py`
  - `src/engine/infrastructure.py`, `src/analytics/hotspots.py`, `scripts/run_s6_infrastructure.py`
  - `scripts/02_run_simulation.py`, `scripts/04_dashboard_app.py`, `README.md`

---

## 2. Wspólny Zamrożony Kontrakt 6 Scenariuszy (`S1`–`S6`)

| ID | Nazwa | `scenario` | `n_vans` | `day_type` | `weather` | `infra` | Źródło danych |
| :-: | :--- | :-: | :-: | :-: | :-: | :-: | :--- |
| **`S1`** | Bazowy (Brak relokacji) | `A` | `0` | `weekday` | `dry` | `base` | `03_batch_experiments.py` |
| **`S2`** | Reaktywny (Progowy) | `B` | `4` (skala `1..8`) | `weekday` | `dry` | `base` | `03_batch_experiments.py` |
| **`S3`** | Predykcyjny (Wyprzedzający) | `C` | `4` (skala `1..8`) | `weekday` | `dry` | `base` | `03_batch_experiments.py` |
| **`S4`** | Pogoda — Ulewny Deszcz | `A`/`B`/`C` | `0`, `2`, `4`, `6` | `weekday` | `rain` | `base` | `03_batch_experiments.py` |
| **`S5`** | Weekend Rekreacyjny | `A`/`B`/`C` | `0`, `2`, `4` | `weekend` | `dry` (+ `rain`) | `base` | `03_batch_experiments.py` (DODAJ!) |
| **`S6`** | Nowe Stacje (Infrastruktura) | `A`/`C` | `0`, `2`, `4` | `weekday` | `dry` | `new_stations` | `reports/s6_infrastructure_summary.csv` (od Osoby 1) |

---

## 3. Lista TODO (krok po kroku)

### Krok 1: Naprawa 3 krytycznych błędów w `src/analytics/stats.py` i `scripts/analyze_experiments.py`
- [ ] **Bug #1 — Mieszanie wariantów wrażliwości z bazowym `N=4`:**
  - W `src/analytics/stats.py` dodaj funkcję pomocniczą `filter_default_params(runs: pl.DataFrame) -> pl.DataFrame`, która wybiera wyłącznie domyślne hiperparametry:
    - `van_capacity == 25` (`VAN_CAPACITY_DEFAULT`),
    - `thr_low == 0.1` (`THR_LOW_DEFAULT`), `thr_high == 0.9` (`THR_HIGH_DEFAULT`),
    - dla `scenario == "C"`: `horizon_min == 60` (`HORIZON_MIN_DEFAULT`); dla `A`/`B`: `horizon_min == 0`.
  - Użyj `filter_default_params` w `_aligned_pair(...)`, `evaluate_hypotheses(...)` i `summarize_hourly(...)` — w przeciwnym razie `join(on="seed")` zrobi iloczyn kartezjański z wariantami `H=30/120`, `K=15/35`, `thr 20/80`!
  - W `summarize_kpis(...)` dodaj opcję pełnego grupowania po `("scenario", "n_vans", "van_capacity", "thr_low", "thr_high", "horizon_min", "weather", "day_type")` — zapisz warianty wrażliwości do osobnej czystej tabeli `reports/sensitivity_summary_95ci.csv`, a główną tabelę bazową do `reports/kpi_summary_95ci.csv`.
- [ ] **Bug #2 — Prawdziwa weryfikacja Hipotezy H6 (Pogoda: `rain` vs `dry`):**
  - Obecnie `H6` w `stats.py` testuje `unavailability_min` (C vs B w słoneczny dzień), co jest niezgodne z Rozdziałem 1.3 raportu (H6 = wpływ deszczu na popyt i wymaganą wielkość floty!).
  - Zmień `H6` tak, aby testowała sparowane porównanie **pogoda deszczowa (`weather="rain"`) vs bezdeszczowa (`weather="dry"`)**: np. porównanie `fail_rent_pct` lub `unavailability_min` w `C(N=2, rain)` vs `C(N=4, dry)` oraz spadek popytu `demand_total` w `rain` vs `dry` (z zachowaniem fallbacku, gdyby ktoś odpalił z `--mock`, gdzie nie ma `rain`).
  - Dodatkowo zachowaj statystykę `unavailability_min` C vs B jako element H2 (lub osobną metrykę w tabeli podsumowującej).
- [ ] **Bug #3 — Zakaz cichego nadpisywania raportów mockami:**
  - W `scripts/analyze_experiments.py` dodaj wyraźny log i walidację: jeśli nie podano flagi `--mock`, a brak `data/outputs/metrics/metrics_runs.csv` (lub ma `< 100` wierszy), skrypt ma rzucić czytelny komunikat błędu zamiast po cichu generować raport na mockach!
  - Sprawdź też, jak w prawdziwym silniku wychodzi **H5** (`C(N=4)` vs `B(N=6)`): **zaraportuj wynik w 100% uczciwie** na podstawie prawdziwych 30 replikacji (niezależnie czy wyjdzie *Potwierdzona*, czy *Częściowo potwierdzona / Odrzucona* — sprawdź zarówno `service_rate_pct`, jak i `fail_total` oraz `van_km`!). W `_build_recommendations_markdown()` wylicz wszystkie procenty i opisy **dynamicznie z danych**, zero hardkodowanych liczb!

### Krok 2: Rozszerzenie `scripts/03_batch_experiments.py` o Scenariusz S5 (Weekend)
- [ ] W `build_experiment_grid(...)` dodaj nowy blok **`weekend`** (uruchamiany w `suite in ("all", "sensitivity", "weekend")`):
  - `A (N=0, day_type="weekend", weather="dry")`
  - `B (N=2, 4, day_type="weekend", weather="dry")`
  - `C (N=2, 4, day_type="weekend", weather="dry", horizon_min=60)`
  - `A (N=0, day_type="weekend", weather="rain")` oraz `C (N=2, day_type="weekend", weather="rain")`
- [ ] Upewnij się, że dla `save_snapshots_seed=1` zapisują się również snapshoty dla kluczowych scenariuszy `S1`–`S5` (`A_n0_s1.json`, `B_n4_s1.json`, `C_n4_s1.json`, `C_n2_s1_wx-rain.json`, `C_n4_s1_dt-weekend.json`) oraz dodaj w `extra_params` odpowiednie `"preset": "S1".."S5"` dla tych 5 głównych konfiguracji, żeby Dashboard Osoby 3 od razu je rozpoznał!

### Krok 3: Uruchomienie PRAWDZIWYCH 30 replikacji CRN
- [ ] Upewnij się, że istnieją `data/processed/{stations.json,lambda_15min.parquet,od_matrix.parquet}` (w razie potrzeby odpal `uv run python scripts/01_prepare_data.py`).
- [ ] Uruchom pełny wielordzeniowy batch CRN na prawdziwym silniku DES:
  ```bash
  uv run python scripts/03_batch_experiments.py --seeds 30 --suite all --save-snapshots-seed 1
  ```
- [ ] Zweryfikuj, że `data/outputs/metrics/metrics_runs.csv` ma popyt dla `weekday, dry` rzędu **~107–109 tys.** (a NIE `74 382` z mocka!) i pełne 30 replikacji (`seed = 1..30`) dla każdej konfiguracji.

### Krok 4: Przegenerowanie tabel i nowe wykresy (`src/analytics/plots.py` + `scripts/analyze_experiments.py`)
- [ ] Uruchom `uv run python scripts/analyze_experiments.py` (bez `--mock`!), aby przegenerować na prawdziwych danych:
  - `reports/kpi_summary_95ci.csv`
  - `reports/sensitivity_summary_95ci.csv`
  - `reports/hypotheses_h1_h6.{csv,md,tex}`
  - `reports/wnioski_i_rekomendacje.md`
  - `reports/figures/fig_hourly_unserved.{png,pdf}`
  - `reports/figures/fig_fleet_pareto.{png,pdf}`
  - `reports/figures/fig_cost_efficiency.{png,pdf}`
  - `reports/figures/fig_kpi_summary.{png,pdf}`
- [ ] Dodaj do `src/analytics/plots.py` **2 nowe figury wektorowe (`.png` + `.pdf`, 300 DPI)**:
  1. **`fig_weather_and_weekend.{png,pdf}`:** dwupanelowy wykres porównujący **S1/S3 (dzień roboczy sucho)** vs **S4 (deszcz)** vs **S5 (weekend)** — Panel A: poziom obsługi `service_rate_pct` i odrzucenia `fail_total` (z 95% CI), Panel B: godzinowy profil odrzuceń (widoczny brak porannego szczytu w weekend i spłaszczenie w deszczu!).
  2. **`fig_scenarios_overview_s1_s6.{png,pdf}`:** jeden przejrzysty wykres zbiorczy na prezentację zestawiający obok siebie wszystkie 6 scenariuszy (**S1 Bazowy**, **S2 Reaktywny**, **S3 Predykcyjny**, **S4 Deszcz**, **S5 Weekend** + automatycznie **S6 Nowe Stacje**, jeśli w `reports/s6_infrastructure_summary.csv` są już wyniki Osoby 1; dopóki nie ma pliku S6, wykres działa bez błędu na S1–S5 i po merge'u Osoby 1 wystarczy raz jeszcze odpalić `analyze_experiments.py`!).

### Krok 5: Testy jednostkowe (`tests/test_analytics.py`)
- [ ] Dodaj testy sprawdzające:
  - `filter_default_params` (czy warianty `H=30`, `K=15`, `thr=0.20` NIE zaburzają średnich bazowego `N=4`),
  - poprawność nowego testu `H6` (deszcz vs sucho),
  - agregację `day_type="weekend"` (S5),
  - generowanie wszystkich figur (w tym `fig_weather_and_weekend` i `fig_scenarios_overview_s1_s6`).

### Krok 6: Materiał na Prezentację 8 min (Twoje ~3 min / 3–4 slajdy)
- [ ] Przygotuj krótkie tezy (w pliku lub dla Osoby 3) na swoje 3–4 slajdy:
  1. **Porównanie S1 vs S2 vs S3** (`fig_hourly_unserved` + `fig_kpi_summary` — prawdziwe liczby z 30 replikacji DES).
  2. **Skalowanie floty i efektywność kosztowa** (`fig_fleet_pareto` + `fig_cost_efficiency`).
  3. **Pogoda (S4) i Weekend (S5)** (`fig_weather_and_weekend` — jak zmienia się system poza typowym dniem roboczym).
  4. **Tabela weryfikacji hipotez H0–H6** (`hypotheses_h1_h6.md` + `fig_scenarios_overview_s1_s6`).

---

## 4. Definition of Done (przed otwarciem PR)
```bash
uv run python scripts/03_batch_experiments.py --seeds 30 --suite all --save-snapshots-seed 1
uv run python scripts/analyze_experiments.py
uv run pytest -v
uv run ruff check src scripts tests
```
- Wszystkie testy przechodzą (`0 failed`), `ruff` daje `All checks passed!`.
- W `reports/kpi_summary_95ci.csv` dla `A, 0, dry, weekday` wartość `demand_total` wynosi ~`108 000` (potwierdzenie, że dane są z prawdziwego DES, a nie z mocka `74 382`).
- Wygenerowane są wszystkie 6 figur analitycznych (`.png` + `.pdf`) i aktualne tabele `hypotheses_h1_h6.*`.
