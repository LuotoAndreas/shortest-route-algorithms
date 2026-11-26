# Route Search Study

Ohjelma visualisoi kolmea reitinhakualgoritmia ja suorittaa niiden tutkimusajot synteettisillä tiekartoilla. Tutkimuksessa käytetty Python-versio on CPython 3.12.3.

Luo ja aktivoi virtuaaliympäristö Windowsissa sekä asenna riippuvuudet:

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

Käynnistä käyttöliittymä (Tämä on vain visualisointia varten, tulosten kannalta turha):

```bash
python -m route_search.gui
```

Oikeita tuloksia varten tutkimusskriptin ajamiskomento(Tämä vie joitakin minuutteja):

```bash
python -m route_search.experiment run --enable-final-run
```

Muodosta taulukot mediaaneista sekä ala- ja yläkvartiilit
```bash
python -m route_search.summarize
```
Tämä luo tiedostot ja muodostaa taulukon komentoriville ymmärrettävämmässä muodossa