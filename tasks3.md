# TASKS 3 — Osoba 3: Katalog S1–S6 w Kodzie + Przełącznik w Dashboardzie 3D + Prezentacja 8 min & „Jak uruchomić”

> **Cel dla Ciebie i Twojego agenta AI:** Sprawić, aby **wszystkie 6 scenariuszy (`S1`–`S6`) miało jedno jawne miejsce w kodzie** i dało się je **włączać jednym kliknięciem w Dashboardzie 3D** (w tym zestawiać dowolną parę w Split-Screen i wizualnie wyróżniać nowe stacje S6 na mapie), dopracować instrukcję „Jak uruchomić” + diagram modelu oraz złożyć kompletną, zwięzłą **8-minutową prezentację** (slajdy + film demo).  
> **Uwaga:** Raportem PDF zajmuje się Osoba 4 — Ty dostarczasz jej gotowy diagram modelu i krótką instrukcję uruchomienia.

---

## 1. Gałąź Git i Granica Plików (ZERO konfliktów z Osobą 1 i 2)

- **Utwórz gałąź z aktualnego `main`:**
  ```bash
  git checkout main && git pull origin main
  git checkout -b feature/dashboard-6-scenarios-and-deck
  ```
- **Pliki, które EDYTUJESZ / TWORZYSZ (Twój wyłączny obszar):**
  - `src/common/scenarios.py` (NOWY — centralny katalog 6 scenariuszy `S1`–`S6`)
  - `scripts/02_run_simulation.py`
  - `scripts/04_dashboard_app.py`
  - `tests/test_scenarios.py` (NOWY)
  - `README.md`
  - `presentation/` (NOWY katalog — slajdy + diagram modelu + skrypt mówców na 8 min)
  - `reports/media/` (ewentualny dodatkowy klip 15–20 s ze Split-Screen `S1 vs S6` po merge'u Osoby 1)
- **Pliki, których NIE DOTYKASZ (edytują je Osoba 1 i Osoba 2):**
  - `src/engine/des.py`, `src/common/contracts.py`
  - `src/engine/infrastructure.py`, `src/analytics/hotspots.py`, `scripts/run_s6_infrastructure.py`
  - `src/analytics/stats.py`, `src/analytics/plots.py`, `scripts/03_batch_experiments.py`, `scripts/analyze_experiments.py`

---

## 2. Wspólny Zamrożony Kontrakt 6 Scenariuszy (`S1`–`S6`)

To jest oficjalny katalog, który zakodujesz w `src/common/scenarios.py` i uwidocznisz w Dashboardzie:

| ID | Nazwa | `scenario` | `n_vans` | `day_type` | `weather` | `infra` | Kolor akcentu | Plik snapshotu (`seed=1`) |
| :-: | :--- | :-: | :-: | :-: | :-: | :-: | :-: | :--- |
| **`S1`** | **Bazowy (Brak relokacji)** | `A` | `0` | `weekday` | `dry` | `base` | `#FFB547` | `A_n0_s1.json` |
| **`S2`** | **Reaktywny (Progowy)** | `B` | `4` | `weekday` | `dry` | `base` | `#FF6FB5` | `B_n4_s1.json` |
| **`S3`** | **Predykcyjny (Wyprzedzający)** | `C` | `4` | `weekday` | `dry` | `base` | `#3DDCFF` | `C_n4_s1.json` |
| **`S4`** | **Pogoda — Ulewny Deszcz** | `C` | `2` | `weekday` | `rain` | `base` | `#60A5FA` | `C_n2_s1_wx-rain.json` |
| **`S5`** | **Weekend Rekreacyjny** | `C` | `4` | `weekend` | `dry` | `base` | `#A78BFA` | `C_n4_s1_dt-weekend.json` |
| **`S6`** | **Nowe Stacje (Infrastruktura)** | `C` | `2` | `weekday` | `dry` | `new_stations` | `#34D399` | `C_n2_s1_infra-new_stations.json` *(oraz opcjonalnie `A_n0_s1_infra-new_stations.json` / `infra-expand`)* |

---

## 3. Lista TODO (krok po kroku)

### Krok 1: Centralny rejestr 6 scenariuszy (`src/common/scenarios.py`) + CLI w `scripts/02_run_simulation.py`
- [ ] Utwórz `src/common/scenarios.py` z `@dataclass(frozen=True, slots=True) class ScenarioPreset`:
  - pola: `preset_id: str` (`"S1"`..`"S6"`), `name: str`, `short_desc: str`, `accent: str`, `scenario: str`, `n_vans: int`, `day_type: str`, `weather: str`, `infra: str = "base"`, `horizon_min: int = 60`, `van_capacity: int = 25`, `thr_low: float = 0.10`, `thr_high: float = 0.90`.
  - zdefiniuj słownik `SCENARIO_PRESETS: dict[str, ScenarioPreset]` dla `S1`–`S6` oraz helper `infer_preset_id(meta: dict, variant: str = "") -> str | None` (który najpierw czyta `meta["params"].get("preset")`, a jeśli brak — dopasowuje po `(scenario, n_vans, day_type, weather, infra)`).
- [ ] Rozbuduj `scripts/02_run_simulation.py`:
  - dodaj flagę `--preset` (`choices=["S1", "S2", "S3", "S4", "S5", "S6"]`),
  - dodaj flagę `--all-presets` (1 komenda odpala po kolei wszystkie dostępne presety `S1`–`S6` dla `--seed 1` i zapisuje snapshoty w `data/outputs/snapshots/`),
  - dodaj flagę `--infra` (`choices=["base", "expand", "new_stations"]`, domyślnie `"base"`): jeśli `infra != "base"`, spróbuj bezpiecznie zaimportować `apply_infrastructure` z `engine.infrastructure` (od Osoby 1); jeśli moduł nie został jeszcze zmergowany, wypisz czytelny komunikat zamiast crashować pozostałe presety `S1`–`S5`!
  - przekaż do `engine.run(...)`: `run_id` (z sufiksem `_infra-{infra}` gdy `infra != "base"`) oraz `extra_params={"weather_mult": round(w_mult, 4), "preset": preset_id, "infra": infra}`.

### Krok 2: Przełącznik 6 scenariuszy w Dashboardzie 3D (`scripts/04_dashboard_app.py`)
- [ ] **Nowy tryb wyboru w sidebarze — „6 Scenariuszy prezentacyjnych (S1–S6)”** (domyślny, obok przełącznika „Zaawansowany / wszystkie pliki”):
  - Użytkownik wybiera w prostym selektorze np. `S1 · Bazowy (Brak relokacji)` vs `S3 · Predykcyjny` (lub dowolną parę z `S1`–`S6` w trybie **Split-Screen**, np. `S1 vs S6`, `S3 vs S4`, `S3 vs S5`!).
  - Każdy scenariusz wyświetla swój kolor akcentu, opis oraz czytelne chipy w nagłówku karty (`weekday/weekend`, `sucho/deszcz`, `baza 383 stacje / +15 nowych stacji`).
- [ ] **Przycisk „Wygeneruj brakujący scenariusz na żywo” w sidebarze:**
  - Jeśli wybranego presetu `S1`–`S6` nie ma jeszcze w `data/outputs/snapshots/`, w sidebarze pojawia się przycisk `Uruchom symulację Sx (seed=1)` (~1.5 s), który wywołuje `run_single(...)` z `scripts/02_run_simulation.py`, czyści cache `discover_runs.clear()` i od razu ładuje nowy scenariusz bez wychodzenia z przeglądarki!
- [ ] **Wizualne wyróżnienie nowych stacji S6 na mapie 3D (PyDeck):**
  - W `load_run()` oznacz stacje, których `station_id.startswith("NEW_")` kolumną `is_new = True`.
  - Dodaj w `build_deck()` osobną lekką warstwę `ScatterplotLayer` (neonowo-zielony/złoty pierścień u podstawy nowych stacji) + prefiks `★ NOWA STACJA · ` w tooltipie, żeby prowadzący od razu widział na mapie 3D, gdzie dokładnie dołożono stacje w Scenariuszu S6!
- [ ] **Obsługa etykiet wariantów w `_variant_label()`:**
  - Dodaj obsługę tokenów `infra-expand` (`rozbudowa doków +25`) oraz `infra-new_stations` (`+15 nowych stacji`).

### Krok 3: Testy (`tests/test_scenarios.py`) + „Jak uruchomić” (`README.md`)
- [ ] Napisz `tests/test_scenarios.py`:
  - sprawdź, że `SCENARIO_PRESETS` ma dokładnie co najmniej 6 unikalnych kluczy `S1`..`S6`,
  - sprawdź, że każdy preset ma unikalną kombinację `(scenario, n_vans, day_type, weather, infra)` (czyli faktycznie są to różne scenariusze!),
  - przetestuj `infer_preset_id(...)` na wszystkich 6 presetach.
- [ ] Dopracuj sekcję **„Jak uruchomić (Quick Start — 6 scenariuszy)”** w `README.md`:
  - Maksymalnie 4 kopiowalne komendy: (1) `uv sync`, (2) `uv run python scripts/01_prepare_data.py`, (3) `uv run python scripts/02_run_simulation.py --all-presets`, (4) `uv run streamlit run scripts/04_dashboard_app.py`, plus tabela 6 scenariuszy `S1`–`S6` i linki do nagrań wideo.

### Krok 4: Diagram modelu + Szablon Prezentacji 8 min (`presentation/`)
- [ ] Stwórz czysty diagram architektury modelu DES/ABM (`presentation/model_architecture.mmd` + wyrenderowany `.png`/`.svg` lub matplotlib), pokazujący: *Dane (CSV + GBFS + NOAA)* → *Kalibracja NHPP/OD + korekta cenzurowania* → *Pętla zdarzeń `heapq` (klienci + agenty vanów A/B/C + sieć stacji S6)* → *30 replikacji CRN + Dashboard 3D*. (Ten sam diagram dostanie Osoba 4 do raportu PDF!).
- [ ] Przygotuj zwięzły, gotowy szkielet prezentacji na **dokładnie 8 minut** (np. Marp Markdown `presentation/slides.md` lub PowerPoint/Google Slides outline — 8 slajdów, każdy z przypisanym czasem, mówcą i konkretnym wykresem):
  - **Slajd 1 (0:45 — Osoba 3):** Problem biznesowy Citi Bike NYC (asymetria popytu Dolnego Manhattanu, `fig1_spatial_asymmetry.png`).
  - **Slajd 2 (1:00 — Osoba 3):** Architektura modelu DES + ABM (`model_architecture`) i walidacja Tygodnia 4 H0 (`r = 0.997`, `MAE = 0.12 pp`, `fig4_week4_validation.png`).
  - **Slajd 3 (1:00 — Osoba 3):** Katalog 6 scenariuszy (`S1`–`S6`) + **25-sekundowy film** z Dashboardu 3D (przycięty z [demo_dashboard_60s.mp4](file:///home/szostak/Documents/Projects/Semestr5/SSD/ssd-citibike-simulation/reports/media/demo_dashboard_60s.mp4) lub nowy klip z `S1 vs S6`).
  - **Slajd 4 (1:30 — Osoba 2):** Wyniki `S1` vs `S2` vs `S3` + krzywa Pareto floty (`fig_hourly_unserved.png`, `fig_fleet_pareto.png`).
  - **Slajd 5 (1:30 — Osoba 2):** Pogoda (`S4`) i Weekend (`S5`) + tabela weryfikacji hipotez H1–H6 (`fig_weather_and_weekend.png`, `hypotheses_h1_h6.md`).
  - **Slajd 6 (1:30 — Osoba 1):** Rozwiązanie biznesowe — Scenariusz `S6`: gdzie dołożyć nowe stacje i porównanie CAPEX vs OPEX (`fig_s6_new_stations.png`).
  - **Slajd 7 (0:30 — Osoba 1):** Główna rekomendacja inżynierska dla operatora (konkretna konfiguracja floty + stacji + reguła pogodowa).
  - **Slajd 8 (0:15 — Osoba 3):** „Jak uruchomić” (3 komendy `uv run ...` + QR do GitHuba) & podział pracy w zespole.
- [ ] Po zmergowaniu gałęzi Osoby 1 i 2: dograj opcjonalny 20-sekundowy klip wideo ze Split-Screen `S1 vs S6` (z podświetlonymi nowymi stacjami na mapie 3D) i wspólnie wklejcie finalne wykresy w slajdy.

---

## 4. Definition of Done (przed otwarciem PR)
```bash
uv run python scripts/02_run_simulation.py --all-presets --seed 1
uv run pytest -v
uv run ruff check src scripts tests
uv run streamlit run scripts/04_dashboard_app.py
```
- Wszystkie testy przechodzą (`0 failed`), `ruff` daje `All checks passed!`.
- W Dashboardzie 3D da się jednym kliknięciem przełączać wszystkie presety `S1`–`S6` (w tym zestawiać je w Split-Screen), a brakujący preset można wygenerować przyciskiem w sidebarze.
- Gotowy szkielet prezentacji 8 min + diagram modelu w `presentation/` oraz zaktualizowana instrukcja w `README.md`.
