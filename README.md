# Route Search Study

Ohjelma visualisoi kolmea reitinhakualgoritmia ja suorittaa niiden tutkimusajot synteettisillä tiekartoilla. Tutkimuksessa käytetty Python-versio on CPython 3.12.3.

Luo ja aktivoi virtuaaliympäristö Windowsissa sekä asenna riippuvuudet:

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

Käynnistä käyttöliittymä:

```bash
python -m route_search.gui
```

Aja tutkimusskripti(Tämä vie joitakin minuutteja):

```bash
python -m route_search.experiment run --enable-final-run
```

Muodosta taulukot mediaaneista sekä ala- ja yläkvartiilit
```bash
python -m route_search.summarize
```

Tulokset tallentuvat `output/`-hakemistoon seuraavilla nimillä:

- `experiment_scenarios.csv`
- `experiment_scenario_events.csv`
- `experiment_results.csv`
- `experiment_event_results.csv`
- `experiment_timing_samples.csv`
- `experiment_metadata.json`
- `experiment_summary.csv`
- `algorithm_comparisons.csv`
