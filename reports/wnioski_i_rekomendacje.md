# Wnioski Końcowe i Rekomendacja Inżynierska

## 1. Rekomendacja Inżynierska (prawdziwe 30 replikacji CRN)

> **Dla sieci dolnego Manhattanu (383 stacje poniżej 59th St, 22 401 doków, popyt dzienny $101,973$ prób wypożyczeń w bezdeszczowy dzień roboczy) referencyjna strategia predykcyjna (Scenariusz C, $N = 4$ furgonetki, $K = 25$ rowerów, $H = 60\text{ min}$, progi $10\%/90\%$) redukuje utracone wypożyczenia o $35.3\%$ (łączne odrzucenia o $30.0\%$, ratując średnio $7,197$ operacji dziennie i podnosząc poziom obsługi z $90.31\% \pm 0.07\%$ do $93.92\% \pm 0.08\%$) oraz ogranicza niedostępność stacji o $20.6\%$ (o $16,962$ stacjo-minut dziennie) przy koszcie $491.7 \pm 3.1\text{ km}$/dobę ($14.64 \pm 0.25$ uratowanych klientów na $1\text{ km}$).**

---

## 2. Kluczowe wnioski operacyjne i Playbook Wdrożeniowy

1. **Przewaga predykcji nad reaktywnością przy równej flocie ($N = 4$, H2, H2b i H3):** Strategia predykcyjna C podnosi poziom obsługi z $93.27\% \pm 0.07\%$ (B) do **$93.92\% \pm 0.08\%$**, obniżając `fail_rent` o **$-10.5\%$** (z $10,158$ do $9,092$) i niedostępność stacji o **$-3.5\%$** (z $67,536$ do $65,193$ stacjo-min), przy jednocześnie krótszym przebiegu furgonetek ($491.7\text{ km}$ vs $526.0\text{ km}$, $-6.5\%$) i wyższej efektywności kilometra (**$14.64$** vs **$11.14\text{ os./km}$**, **$+31.5\%$**).
2. **Skalowanie floty i uczciwa ocena substytucji (H4 i H5):** Hipoteza H5 (**Odrzucona** dla ścisłego warunku $C(4) > B(6)$ w `service_rate_pct`): w prawdziwym silniku DES flota **C ($N = 4$)** osiąga **$93.92\% \pm 0.08\%$** (`16,759` łącznych odrzuceń) wobec **$94.05\% \pm 0.06\%$** (`16,117` odrzuceń) dla **B ($N = 6$)** — różnica wynosi zaledwie **$-0.13\text{ pp}$**, przy jednoczesnej oszczędności 2 furgonetek i **$314.0\text{ km/dobę}$** ($-39.0\%$ przebiegu). Co istotne, w wyższej skali substytucja zachodzi już ściśle: **C ($N = 6$: $94.94\%$, $762.9\text{ km}$)** przewyższa maksymalną flotę reaktywną **B ($N = 8$: $94.60\%$, $1109.4\text{ km}$)** o $+0.34\text{ pp}$ przy o $-31.2\%$ krótszym przebiegu.
3. **Harmonogram prewencyjnego drenażu i zasilania stref:**
   - **06:15–07:45 (przed szczytem porannym):** Wyprzedzające opróżnianie węzłów docelowych w Midtown i Financial District oraz przerzut rowerów do dzielnic mieszkaniowych o największym odpływie porannym.
   - **14:45–16:15 (przed szczytem popołudniowym):** Odwrócenie wektora relokacji — wyprzedzające zasilenie stref biurowych przed falą powrotów 17:00–19:00.
4. **Dynamiczna modulacja floty w dni deszczowe (Scenariusz S4, H6 — Potwierdzona):** Podczas dni z opadem ciągłym ($\ge 0{,}5\text{ mm/h}$) popyt spada o **$-45.0\%$** (do $56,054$ prób/dzień). Flota zredukowana o połowę do **$N = 2$ furgonetek predykcyjnych** osiąga poziom obsługi **$96.47\% \pm 0.06\%$** przy przebiegu **$243.3\text{ km/dobę}$** (odsetek utraconych wypożyczeń spada z $8.92\%$ w dzień suchy do **$5.50\%$** w deszczu) (przy $N = 4$ poziom obsługi sięga $97.89\%$), uwalniając 2 pojazdy na serwis.
5. **Profil weekendowy bez porannego szczytu (Scenariusz S5):** W weekend popyt wynosi **$74,035$ prób/dzień** ($-27.4\%$ vs dzień roboczy) i jest rozłożony łagodniej w godzinach popołudniowych (brak szczytu 08:00–09:30). Poziom obsługi rośnie z $93.64\%$ (`A, N=0`) do **$97.32\% \pm 0.05\%$** (`C, N=4` przy przebiegu $664.1\text{ km/dobę}$) (już $N = 2$ osiąga $96.05\%$).
6. **Analiza wrażliwości hiperparametrów (`C, N=4`, tabela `sensitivity_summary_95ci.csv`):** Najsilniejszy wpływ ma pojemność furgonetki ($K = 15 \to 93.13\%$, $K = 25 \to 93.92\%$, $K = 35 \to 94.20\%$, zakres $+1.07\text{ pp}$). Horyzont predykcji $H = 60\text{ min}$ ($93.92\%$) wyraźnie poprawia wynik względem $H = 30\text{ min}$ ($93.71\%$) i jest praktycznie zbieżny z $H = 120\text{ min}$ ($93.98\%$), natomiast zmiana progów na $20\%/80\%$ daje zbliżony wynik ($93.92\%$), co potwierdza stabilność strojenia.
7. **Integracja ze Scenariuszem S6 (Infrastruktura — dane Osoby 1):** Wariant hybrydowy S6 (`C, N=2, new_stations`) osiąga poziom obsługi **$92.87\%$** (szczegóły na `fig_scenarios_overview_s1_s6`).

---

## 3. Materiał na prezentację (Slajdy Osoby 2 — ok. 3 min / 4 slajdy)

### Slajd 1: Porównanie S1 vs S2 vs S3 (`fig_hourly_unserved`, `fig_kpi_summary`)
- Realistyczny popyt z 30 replikacji CRN silnika DES: **101,973 prób/dobę** (dzień roboczy, sucho).
- Bez relokacji (S1): poziom obsługi **90.31%**, aż **23,956** odrzuconych operacji dziennie.
- Flota referencyjna N=4: predykcja **S3 (93.92%)** pokonuje reaktywną **S2 (93.27%)**, obcinając utracone wypożyczenia o **10.5%** i przebieg o **6.5%** (492 vs 526 km/d).

### Slajd 2: Skalowanie floty i efektywność kosztowa (`fig_fleet_pareto`, `fig_cost_efficiency`)
- Wyraźnie malejące przychody krańcowe (H4 potwierdzona): każdy kolejny van daje coraz mniejszy przyrost LoS (do **95.69%** przy N=8).
- Efektywność kosztowa (H3 potwierdzona): strategia C ratuje **14.64 os./km** wobec **11.14 os./km** w B (**+31.5%**).
- Uczciwa ocena H5: C(4) (93.92%, 492 km) niemal dorównuje B(6) (94.05%, 806 km) przy **-39.0% km**, a w większej skali C(6) (94.94%) już przewyższa B(8) (94.60%).

### Slajd 3: Pogoda (S4) i Weekend (S5) (`fig_weather_and_weekend`)
- **Deszcz (S4, H6):** popyt spada o **45.0%** (56,054 prób/d); połowa floty C(N=2) osiąga **96.47%** obsługi przy 243 km/d.
- **Weekend (S5):** popyt **74,035 prób/d**; znika poranny szczyt dojazdowy 08:00–09:30, a C(N=4) podnosi poziom obsługi z 93.64% do **97.32%**.

### Slajd 4: Weryfikacja hipotez H0–H6 i przegląd S1–S6 (`hypotheses_h1_h6.md`, `fig_scenarios_overview_s1_s6`)
- Wszystkie testy sparowane na 30 replikacjach CRN (Shapiro–Wilk → t-Student / Wilcoxon, α = 0,05).
- Statusy: H1 (Potwierdzona), H2 (Potwierdzona), H2b (Potwierdzona), H3 (Potwierdzona), H4 (Potwierdzona), H5 (Odrzucona), H6 (Potwierdzona).
- Zbiorczy wykres `fig_scenarios_overview_s1_s6` pozwala jednym rzutem oka porównać wszystkie scenariusze operacyjne i infrastrukturalne.
