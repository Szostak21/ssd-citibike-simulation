# Materiał na Prezentację 8 min — Scenariusz S6 (Osoba 1, ~2,5 min / 2–3 slajdy)

> Wszystkie liczby poniżej pochodzą z **30 replikacji CRN** na prawdziwym silniku DES na pełnym, zsynchronizowanym zestawie **2 684 migawek GBFS** (`101 973` zgłoszeń/dobę w pogodny dzień roboczy, Dolny Manhattan, 383 stacje bazowe) — w 100% spójne z `kpi_summary_95ci.csv` (`S1` i `S3` zgodne co do `0,00%`). Źródło: `reports/s6_infrastructure_summary.csv`, `reports/hotspots_top15.csv`, wykresy: `reports/figures/fig_s6_new_stations.png` oraz `reports/figures/fig_scenarios_overview_s1_s6.png`.

---

## Slajd 6a (~1:00) — Gdzie system się dławi i gdzie dołożyć nowe stacje?
- **Diagnostyka z prawdziwego DES (`S1 Bazowy`):** spośród TOP-15 najbardziej przeciążonych stacji **11 to hotspoty deficytu** (brak rowerów), a **4 to hotspoty przepełnienia** (brak wolnych doków: Tribeca, `E 47 St & Park Ave`, `9 Ave & W 33 St` przy Penn Station).
- **3 główne strefy do interwencji (Panel A wykresu `fig_s6_new_stations.png`):**
  1. **West Village / Meatpacking (`#1 Hudson St & W 13 St`: 1 231 odrz./d, `#2 W 12 St & Hudson St`: 889, `#4 W 16 St & High Line`: 795),**
  2. **Midtown East & Times Square (`#3 Broadway & W 41 St`: 857, `#5 E 51 St & 2 Ave`: 787, `#7 E 51 St & 1 Ave`: 634, `#8 E 53 St & Madison`: 481),**
  3. **Stuyvesant Town & węzły przepełnienia (`#6 E 20 St & FDR Dr`: 728, `#10–#11 Tribeca`, `#12 Grand Central / Park Ave`, `#13 Penn Station`).**
- **Modelowana interwencja S6:** dołożenie **15 nowych stacji satelitarnych (`NEW_01`–`NEW_15`, po 48 doków = +720 doków)** w odległości ~215–249 m wzdłuż siatki Manhattanu (przejmują 35% lokalnego popytu i działają jako bliski bufor dla przekierowań pieszych) w porównaniu z samą rozbudową doków (+25 doków × 15 = +375 doków).

---

## Slajd 6b (~1:00) — CAPEX (nowe stacje/doki) vs OPEX (furgonetki C) vs Hybryda
*(Wstawić Panel B z `fig_s6_new_stations.png`)*

| Wariant | Poziom obsługi (`service_rate`) | Odrzucenia / dobę (`fail_total`) | Uratowani vs S1 | Przebieg floty |
| :--- | :---: | :---: | :---: | :---: |
| **S1: Bazowy (0 vanów)** | `90,31% ± 0,07%` | `23 956` | — | `0 km` |
| **S6a: Rozbudowa doków (+375, 0 vanów)** | `90,61% ± 0,07%` | `23 548` | `+408` (`-1,7%`) | `0 km` |
| **S6b: +15 nowych stacji (0 vanów)** | `90,93% ± 0,08%` | `22 242` | `+1 714` (`-7,2%`) | `0 km` |
| **S3: 4 vany predykcyjne C (baza)** | `93,92% ± 0,08%` | `16 759` | `+7 197` (`-30,0%`) | `492 km` |
| **S6c: Hybryda (+15 stacji + 2 vany C)** | `92,87% ± 0,08%` | `18 255` | `+5 701` (`-23,8%`) | `227 km` (**-54% km**) |
| **S6d: Maksimum (+15 stacji + 4 vany C)** | **`94,28% ± 0,07%`** | **`15 007`** | **`+8 949` (`-37,4%`)** | **`477 km`** (**-15 km vs S3**) |

- **Kluczowa odpowiedź na pytanie „co gdyby dołożyć stacje tam gdzie brakuje rowerów?”:**
  - Samo powiększanie doków (**S6a**) daje skromny efekt (`+0,30 pp`, `-1,7%` odrzuceń), bo nie usuwa kierunkowej asymetrii dojazdów.
  - 15 nowych stacji satelitarnych (**S6b**) jest ponad **4× skuteczniejsze niż rozbudowa doków** (`+1 714` vs `+408` uratowanych operacji), ale **4 vany predykcyjne (S3) ratują nadal ponad 4× więcej klientów niż same nowe stacje (`+7 197` vs `+1 714`)**.

---

## Slajd 7 (~0:30) — Główna rekomendacja biznesowa dla operatora Citi Bike
1. **Priorytet #1 (najwyższy zwrot bez CAPEX budowlanego):** wdrożyć **predykcyjny dyspozytor floty (`S3`, 4 vany C)** — usuwa **30,0%** wszystkich odrzuceń (`7 197` operacji/dobę, `93,92%` LoS).
2. **Priorytet #2 (efekt synergii `S6d`):** dołożenie **15 stacji satelitarnych** w TOP hotspotach obok 4 vanów C daje **efekt synergii**: podnosi poziom obsługi do **94,28%** (`8 949` uratowanych klientów/dobę, **`-37,4%` strat**), **jednocześnie obniżając przebieg furgonetek o 15 km/dobę** (`477 km` vs `492 km`).
3. **Alternatywa niskoemisyjna (`S6c`):** 15 nowych stacji + zaledwie **2 vany C** osiąga **`92,87%`** (`18 255` odrz.) — niemal tyle samo co 4 vany reaktywne (`S2: 93,27%`, `18 101` odrz.), ale przy **-57% przebiegu** (`227` vs `526 km/dobę`) i o połowę mniejszej flocie.
