# Wnioski Końcowe i Rekomendacja Inżynierska

## 1. Rekomendacja Inżynierska (prawdziwe 30 replikacji CRN)

> **Dla sieci dolnego Manhattanu (383 stacje poniżej 59th St, 22 401 doków, popyt dzienny $107,851$ prób wypożyczeń w bezdeszczowy dzień roboczy) referencyjna strategia predykcyjna (Scenariusz C, $N = 4$ furgonetki, $K = 25$ rowerów, $H = 60\text{ min}$, progi $10\%/90\%$) redukuje utracone wypożyczenia o $26.8\%$ (łączne odrzucenia o $26.1\%$, ratując średnio $7,643$ operacji dziennie i podnosząc poziom obsługi z $87.74\% \pm 0.07\%$ do $91.14\% \pm 0.08\%$) oraz ogranicza niedostępność stacji o $19.8\%$ (o $18,537$ stacjo-minut dziennie) przy koszcie $488.4 \pm 2.6\text{ km}$/dobę ($15.65 \pm 0.25$ uratowanych klientów na $1\text{ km}$).**

---

## 2. Kluczowe wnioski operacyjne i Playbook Wdrożeniowy

1. **Przewaga predykcji nad reaktywnością przy równej flocie ($N = 4$, H2, H2b i H3):** Strategia predykcyjna C podnosi poziom obsługi z $90.53\% \pm 0.08\%$ (B) do **$91.14\% \pm 0.08\%$**, obniżając `fail_rent` o **$-7.4\%$** (z $14,707$ do $13,615$) i niedostępność stacji o **$-3.2\%$** (z $77,368$ do $74,904$ stacjo-min), przy jednocześnie krótszym przebiegu furgonetek ($488.4\text{ km}$ vs $521.3\text{ km}$, $-6.3\%$) i wyższej efektywności kilometra (**$15.65$** vs **$11.97\text{ os./km}$**, **$+30.7\%$**).
2. **Skalowanie floty i uczciwa ocena substytucji (H4 i H5):** Hipoteza H5 (**Odrzucona** dla ścisłego warunku $C(4) > B(6)$ w `service_rate_pct`): w prawdziwym silniku DES flota **C ($N = 4$)** osiąga **$91.14\% \pm 0.08\%$** (`21,632` łącznych odrzuceń) wobec **$91.46\% \pm 0.07\%$** (`20,667` odrzuceń) dla **B ($N = 6$)** — różnica wynosi zaledwie **$-0.33\text{ pp}$**, przy jednoczesnej oszczędności 2 furgonetek i **$310.3\text{ km/dobę}$** ($-38.8\%$ przebiegu). Co istotne, w wyższej skali substytucja zachodzi już ściśle: **C ($N = 6$: $92.37\%$, $753.6\text{ km}$)** przewyższa maksymalną flotę reaktywną **B ($N = 8$: $92.20\%$, $1096.6\text{ km}$)** o $+0.17\text{ pp}$ przy o $-31.3\%$ krótszym przebiegu.
3. **Harmonogram prewencyjnego drenażu i zasilania stref:**
   - **06:15–07:45 (przed szczytem porannym):** Wyprzedzające opróżnianie węzłów docelowych w Midtown i Financial District oraz przerzut rowerów do dzielnic mieszkaniowych o największym odpływie porannym.
   - **14:45–16:15 (przed szczytem popołudniowym):** Odwrócenie wektora relokacji — wyprzedzające zasilenie stref biurowych przed falą powrotów 17:00–19:00.
4. **Dynamiczna modulacja floty w dni deszczowe (Scenariusz S4, H6 — Potwierdzona):** Podczas dni z opadem ciągłym ($\ge 0{,}5\text{ mm/h}$) popyt spada o **$-45.0\%$** (do $59,291$ prób/dzień). Flota zredukowana o połowę do **$N = 2$ furgonetek predykcyjnych** osiąga poziom obsługi **$94.86\% \pm 0.07\%$** przy przebiegu **$240.4\text{ km/dobę}$** (odsetek utraconych wypożyczeń spada z $12.62\%$ w dzień suchy do **$7.97\%$** w deszczu) (przy $N = 4$ poziom obsługi sięga $96.42\%$), uwalniając 2 pojazdy na serwis.
5. **Profil weekendowy bez porannego szczytu (Scenariusz S5):** W weekend popyt wynosi **$68,388$ prób/dzień** ($-36.6\%$ vs dzień roboczy) i jest rozłożony łagodniej w godzinach popołudniowych (brak szczytu 08:00–09:30). Poziom obsługi rośnie z $98.29\%$ (`A, N=0`) do **$99.20\% \pm 0.02\%$** (`C, N=4` przy przebiegu $651.7\text{ km/dobę}$) (już $N = 2$ osiąga $98.91\%$).
6. **Analiza wrażliwości hiperparametrów (`C, N=4`, tabela `sensitivity_summary_95ci.csv`):** Najsilniejszy wpływ ma pojemność furgonetki ($K = 15 \to 90.32\%$, $K = 25 \to 91.14\%$, $K = 35 \to 91.51\%$, zakres $+1.19\text{ pp}$). Horyzont predykcji $H = 60\text{ min}$ ($91.14\%$) wyraźnie poprawia wynik względem $H = 30\text{ min}$ ($90.97\%$) i jest praktycznie zbieżny z $H = 120\text{ min}$ ($91.17\%$), natomiast zmiana progów na $20\%/80\%$ daje zbliżony wynik ($91.14\%$), co potwierdza stabilność strojenia.

---

## 3. Materiał na prezentację (Slajdy Osoby 2 — ok. 3 min / 4 slajdy)

### Slajd 1: Porównanie S1 vs S2 vs S3 (`fig_hourly_unserved`, `fig_kpi_summary`)
- Realistyczny popyt z 30 replikacji CRN silnika DES: **107,851 prób/dobę** (dzień roboczy, sucho).
- Bez relokacji (S1): poziom obsługi **87.74%**, aż **29,275** odrzuconych operacji dziennie.
- Flota referencyjna N=4: predykcja **S3 (91.14%)** pokonuje reaktywną **S2 (90.53%)**, obcinając utracone wypożyczenia o **7.4%** i przebieg o **6.3%** (488 vs 521 km/d).

### Slajd 2: Skalowanie floty i efektywność kosztowa (`fig_fleet_pareto`, `fig_cost_efficiency`)
- Wyraźnie malejące przychody krańcowe (H4 potwierdzona): każdy kolejny van daje coraz mniejszy przyrost LoS (do **93.26%** przy N=8).
- Efektywność kosztowa (H3 potwierdzona): strategia C ratuje **15.65 os./km** wobec **11.97 os./km** w B (**+30.7%**).
- Uczciwa ocena H5: C(4) (91.14%, 488 km) niemal dorównuje B(6) (91.46%, 799 km) przy **-38.8% km**, a w większej skali C(6) (92.37%) już przewyższa B(8) (92.20%).

### Slajd 3: Pogoda (S4) i Weekend (S5) (`fig_weather_and_weekend`)
- **Deszcz (S4, H6):** popyt spada o **45.0%** (59,291 prób/d); połowa floty C(N=2) osiąga **94.86%** obsługi przy 240 km/d.
- **Weekend (S5):** popyt **68,388 prób/d**; znika poranny szczyt dojazdowy 08:00–09:30, a C(N=4) podnosi poziom obsługi z 98.29% do **99.20%**.

### Slajd 4: Weryfikacja hipotez H0–H6 i przegląd S1–S6 (`hypotheses_h1_h6.md`, `fig_scenarios_overview_s1_s6`)
- Wszystkie testy sparowane na 30 replikacjach CRN (Shapiro–Wilk → t-Student / Wilcoxon, α = 0,05).
- Statusy: H1 (Potwierdzona), H2 (Potwierdzona), H2b (Potwierdzona), H3 (Potwierdzona), H4 (Potwierdzona), H5 (Odrzucona), H6 (Potwierdzona).
- Zbiorczy wykres `fig_scenarios_overview_s1_s6` pozwala jednym rzutem oka porównać wszystkie scenariusze operacyjne i infrastrukturalne.
