# TASKS 1 — Osoba 1: Scenariusz S6 (Nowe Stacje & Rozbudowa Doków) + Wnioski Biznesowe

> **Cel dla Ciebie i Twojego agenta AI:** Zbudować realny, biznesowy **Scenariusz S6 (Infrastruktura: nowe stacje satelitarne + rozbudowa doków w hotspotach deficytu)**, przetestować go na prawdziwym silniku DES (30 replikacji CRN), porównać opłacalność **CAPEX (nowe stacje/doki) vs OPEX (furgonetki C) vs Hybryda** oraz przygotować swoje 2–3 slajdy do prezentacji 8-minutowej.  
> **Uwaga:** Raportem PDF zajmuje się Osoba 4 — Ty dostarczasz jej gotowe CSV i wykresy `.png`/`.pdf` w `reports/`.

---

## 1. Gałąź Git i Granica Plików (ZERO konfliktów z Osobą 2 i 3)

- **Utwórz gałąź z aktualnego `main`:**
  ```bash
  git checkout main && git pull origin main
  git checkout -b feature/s6-new-stations
  ```
- **Pliki, które TWORZYSZ (Twój wyłączny obszar):**
  - `src/engine/infrastructure.py`
  - `src/analytics/hotspots.py`
  - `scripts/run_s6_infrastructure.py`
  - `tests/test_infrastructure.py`
  - `reports/hotspots_top15.csv`
  - `reports/s6_infrastructure_summary.csv`
  - `reports/figures/fig_s6_new_stations.png` oraz `reports/figures/fig_s6_new_stations.pdf`
  - `data/processed/stations_s6_expand.json` oraz `data/processed/stations_s6_new.json` (generowane skryptem)
- **Pliki, których NIE DOTYKASZ (edytują je Osoba 2 i Osoba 3):**
  - `src/engine/des.py`, `src/common/contracts.py`, `src/common/scenarios.py`
  - `src/analytics/stats.py`, `src/analytics/plots.py`, `scripts/03_batch_experiments.py`, `scripts/analyze_experiments.py`
  - `scripts/02_run_simulation.py`, `scripts/04_dashboard_app.py`, `README.md`

---

## 2. Wspólny Zamrożony Kontrakt 6 Scenariuszy (`S1`–`S6`)

Wszystkie 3 osoby trzymają się tych samych ID i konwencji nazw snapshotów (bez łamania `contracts.py` v1.0):

| ID | Nazwa | `scenario` | `n_vans` | `day_type` | `weather` | `infra` | Przykładowy plik snapshotu (`seed=1`) |
| :-: | :--- | :-: | :-: | :-: | :-: | :-: | :--- |
| `S1` | Bazowy (Brak relokacji) | `A` | `0` | `weekday` | `dry` | `base` | `A_n0_s1.json` |
| `S2` | Reaktywny (Progowy) | `B` | `4` | `weekday` | `dry` | `base` | `B_n4_s1.json` |
| `S3` | Predykcyjny (Wyprzedzający) | `C` | `4` | `weekday` | `dry` | `base` | `C_n4_s1.json` |
| `S4` | Pogoda — Ulewny Deszcz | `C` | `2` | `weekday` | `rain` | `base` | `C_n2_s1_wx-rain.json` |
| `S5` | Weekend Rekreacyjny | `C` | `4` | `weekend` | `dry` | `base` | `C_n4_s1_dt-weekend.json` |
| **`S6`** | **Nowe Stacje (Infrastruktura)** | `A` / `C` | `0` / `2` | `weekday` | `dry` | `new_stations` / `expand` | `C_n2_s1_infra-new_stations.json`, `A_n0_s1_infra-new_stations.json`, `A_n0_s1_infra-expand.json` |

**Kluczowy kontrakt Twojego modułu `src/engine/infrastructure.py` (z niego skorzystają potem Osoba 2 i 3):**
```python
def apply_infrastructure(
    mode: str,  # "base" | "expand" | "new_stations"
    stations: list,
    lambda_df: pl.DataFrame,
    od_df: pl.DataFrame,
    hotspots_csv: Path | None = None,
    top_k: int = 15,
    extra_docks: int = 25,
    new_station_capacity: int = 48,
    split_share: float = 0.35,
    save_dir: Path | None = PROCESSED,
) -> tuple[list, pl.DataFrame, pl.DataFrame, str]:
    """Zwraca (stations_mod, lambda_df_mod, od_df_mod, stations_filename)."""
```
- `stations_filename`:
  - `"stations.json"` dla `mode == "base"`,
  - `"stations_s6_expand.json"` dla `mode == "expand"`,
  - `"stations_s6_new.json"` dla `mode == "new_stations"`.
- **Oznaczenie nowych stacji (dla Dashboardu 3D Osoby 3):**
  - Każda dodana stacja satelitarna MUSI mieć `station_id` zaczynające się od prefiksu `"NEW_"` (np. `"NEW_01"` .. `"NEW_15"`), `name` w formacie `"NEW: <nazwa stacji-matki> (Sat)"`, `gbfs_id=None`, `capacity_source="imputed"`.
- **Zapis snapshotów S6 (dla Dashboardu 3D Osoby 3):**
  - Wywołuj istniejące `SimulationEngine(..., stations_file=stations_filename)` oraz `engine.run(stream, run_id=..., extra_params={"weather_mult": 1.0, "preset": "S6", "infra": mode})`.
  - Zapisuj snapshoty `seed=1` do `data/outputs/snapshots/` pod nazwami:
    - `A_n0_s1_infra-expand.json`
    - `A_n0_s1_infra-new_stations.json`
    - `C_n2_s1_infra-new_stations.json`
    - `C_n4_s1_infra-new_stations.json`

---

## 3. Lista TODO (krok po kroku)

### Krok 1: Diagnostyka hotspotów na prawdziwym silniku DES (`src/analytics/hotspots.py`)
- [ ] Napisz funkcję `compute_station_hotspots(seeds: list[int] = [1, 2, 3, 4, 5], top_k: int = 15) -> pl.DataFrame`, która uruchamia **prawdziwy** `SimulationEngine` w Scenariuszu A (`weekday`, `dry`) na bazowych `data/processed/stations.json` (bez modyfikowania `des.py` — zlicz per-station `fail_rent` i `fail_return` sumując wektory `frame["fail_rent"]` i `frame["fail_return"]` po wszystkich klatkach z `res.snapshots["frames"]`!).
- [ ] Uśrednij straty per stacja po replikacjach i wyznacz kolumny:
  - `rank`, `station_id`, `name`, `lat`, `lon`, `capacity`, `fail_rent_mean`, `fail_return_mean`, `fail_total_mean`, `dominant_issue` (`"deficit"` gdy `fail_rent >= fail_return`, inaczej `"overflow"`).
- [ ] Zapisz TOP-15 stacji do `reports/hotspots_top15.csv`.

### Krok 2: Moduł modyfikacji sieci (`src/engine/infrastructure.py`)
- [ ] Zaimplementuj `apply_infrastructure(...)` dokładnie zgodnie z sygnaturą z Sekcji 2.
- [ ] **Wariant `"expand"` (S6a — rozbudowa istniejących stacji):**
  - Dla TOP-`top_k` (domyślnie 15) stacji z `hotspots_top15.csv` (lub wyliczonych dynamicznie) zwiększ `capacity` o `extra_docks` (np. `+25` doków na stację; łącznie `+375` nowych doków w najbardziej przeciążonych punktach).
  - Zapisz pełny, zwalidowany przez `contracts.validate_stations(...)` plik `data/processed/stations_s6_expand.json`.
- [ ] **Wariant `"new_stations"` (S6b — dołożenie nowych stacji satelitarnych tam gdzie brakuje rowerów/doków):**
  - Dla każdej z TOP-`top_k` (np. 15) stacji-matek wyznacz współrzędne satelity przesunięte o ~180 m w stronę sąsiedniego kwartału (sprawdź `point_in_polygon` z `src/common/geo.py`, żeby **każda nowa stacja leżała wewnątrz `MANHATTAN_POLYGON`**, a nie w rzece Hudson/East River!).
  - Utwórz obiekty `Station` z kolejnymi `idx = N .. N+top_k-1`, `station_id = f"NEW_{k:02d}"`, `capacity = new_station_capacity` (48 doków), `capacity_source = "imputed"`, `gbfs_id = None`, `aliases = []`.
  - **Przelicz symetrycznie `neighbors`** (wszystkie stacje w odległości `manhattan_m <= WALK_RADIUS_M`, bez samej siebie) — dzięki temu klienci z pieszym przekierowaniem naturalnie przechodzą między stacją-matką a nową satelitą!
  - **Podziel popyt i zwroty (`lambda_df_mod`, `od_df_mod`) z zachowaniem masy 100%:**
    - W `lambda_df`: dla każdej stacji-matki $p$ pomnóż jej `lambda` i `return_rate` przez `(1 - split_share)` (np. `0.65`), a dla satelity `NEW_k` dodaj wiersze z `split_share` (`0.35`) wartości stacji-matki.
    - W `od_df`:
      - wiersze z `origin_id == p`: skopiuj dla `origin_id = NEW_k` z identycznym rozkładem `prob` (bo `prob` to rozkład warunkowy $P(j \mid i, h)$, suma = 1!),
      - wiersze z `dest_id == p`: rozdziel `prob` na `(1 - split_share) * prob` dla `dest_id = p` oraz `split_share * prob` dla `dest_id = NEW_k` (z zachowaniem identycznych `dur_mu`, `dur_sigma` i sumy prawdopodobieństw = `1.0` w każdej grupie `(day_type, hour, origin_id)`!).
  - Zapisz i zwaliduj `data/processed/stations_s6_new.json` przez `contracts.validate_stations(...)`.

### Krok 3: Runner eksperymentów S6 (`scripts/run_s6_infrastructure.py`)
- [ ] Napisz skrypt CLI (obsługujący `--seeds 30`, `--workers`, `--top-k 15`), który dla `seed = 1..30` (CRN!) uruchamia wielordzeniowo na prawdziwym DES:
  1. `A (N=0, base)` — punkt odniesienia `S1`,
  2. `C (N=4, base)` — optymalna flota bez nowych stacji `S3`,
  3. `A (N=0, expand)` — **S6a**: tylko rozbudowa doków (+375 doków), bez vanów,
  4. `A (N=0, new_stations)` — **S6b**: tylko 15 nowych stacji satelitarnych, bez vanów,
  5. `C (N=2, new_stations)` — **S6c (Hybryda)**: 15 nowych stacji + mała flota 2 vanów predykcyjnych,
  6. `C (N=4, new_stations)` — **S6d (Maksimum)**: 15 nowych stacji + 4 vany predykcyjne.
- [ ] Dla `seed == 1` zapisz zwalidowane snapshoty (`contracts.validate_snapshots`) w `data/outputs/snapshots/` zgodnie z konwencją z Sekcji 2 (żeby Osoba 3 mogła je od razu odpalić w Dashboardzie!).
- [ ] Policz średnie i 95% przedziały ufności (`demand_total`, `rentals_ok`, `service_rate_pct`, `fail_rent`, `fail_return`, `fail_total`, `unavailability_min`, `van_km`, `bikes_moved`, `saved_total_vs_S1`) oraz sparowane testy t-Studenta/Wilcoxona (`S6a/S6b/S6c` vs `S1` i vs `S3`).
- [ ] Zapisz zbiorczą tabelę do **`reports/s6_infrastructure_summary.csv`** (kolumny: `variant_id`, `label`, `scenario`, `n_vans`, `infra`, `n_reps`, `demand_total_mean`, `service_rate_pct_mean`, `service_rate_pct_ci95`, `fail_rent_mean`, `fail_rent_ci95`, `fail_return_mean`, `fail_total_mean`, `fail_total_ci95`, `unavailability_min_mean`, `unavailability_min_ci95`, `van_km_mean`, `saved_total_mean`, `p_vs_base`).

### Krok 4: Wykres biznesowy S6 (`reports/figures/fig_s6_new_stations.{png,pdf}`)
- [ ] Wygeneruj dwupanelową figurę 300 DPI (`.png` + `.pdf`, spójną stylistycznie z `src/viz/eda.py`):
  - **Panel A:** Mapa Dolnego Manhattanu z wszystkimi 383 stacjami (tło), podświetlonymi TOP-15 hotspotami strat (czerwony/fioletowy) i zaznaczonymi **15 proponowanymi nowymi stacjami** (gwiazdki/diamenty z podpisami top 5 lokalizacji, np. Stuyvesant Town, West Village, Penn Station, Midtown East).
  - **Panel B:** Wykres porównawczy `Poziom obsługi [%]` i `Nieobsłużeni klienci` (z wąsami 95% CI) dla: `S1 Bazowy`, `S6a Rozbudowa doków`, `S6b Nowe stacje (0 vanów)`, `S3 Predykcyjny (4 vany)`, `S6c Hybryda (Nowe stacje + 2 vany)`, `S6d Nowe stacje + 4 vany`.

### Krok 5: Testy jednostkowe (`tests/test_infrastructure.py`)
- [ ] Test walidacji `stations_s6_expand.json` i `stations_s6_new.json` przez `contracts.validate_stations`.
- [ ] Test sprawdzenia, że wszystkie nowe stacje `NEW_*` leżą wewnątrz `MANHATTAN_POLYGON` i mają niepustą listę sąsiadów.
- [ ] Test zachowania masy popytu: `sum(lambda_new) == sum(lambda_orig)` (z dokładnością `1e-6`) oraz dla każdej `(day_type, hour, origin_id)` suma `prob` w `od_new` wynosi `1.0`.
- [ ] Test dymny 24h symulacji DES na zmodyfikowanej sieci (`seed=1`) + walidacja snapshotu.

### Krok 6: Materiał na Prezentację 8 min (Twoje ~2,5 min / 2–3 slajdy)
- [ ] Przygotuj krótkie punkty tekstowe (w pliku lub dla Osoby 3) na 2–3 slajdy:
  1. **Gdzie system się dławi i gdzie postawić nowe stacje?** (Panel A mapy + 3 najważniejsze dzielnice).
  2. **CAPEX (nowe stacje/doki) vs OPEX (furgonetki predykcyjne) vs Hybryda** (Panel B + konkretne liczby z `s6_infrastructure_summary.csv`).
  3. **Rekomendacja biznesowa dla operatora Citi Bike** (2–3 zdania podsumowania: co wdrażać w pierwszej kolejności).

---

## 4. Definition of Done (przed otwarciem PR)
```bash
uv run python scripts/run_s6_infrastructure.py --seeds 30
uv run pytest -v
uv run ruff check src scripts tests
```
- Wszystkie testy przechodzą (`0 failed`), `ruff` daje `All checks passed!`.
- W `reports/` istnieją: `hotspots_top15.csv`, `s6_infrastructure_summary.csv`, `figures/fig_s6_new_stations.{png,pdf}`.
- W `data/outputs/snapshots/` istnieją zwalidowane snapshoty `seed=1` dla wariantów `infra-expand` i `infra-new_stations`.
