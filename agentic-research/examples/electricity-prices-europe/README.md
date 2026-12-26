# Household electricity prices in Europe: choosing a planning figure

What price per kilowatt-hour should a household budget for? The file answers from two Eurostat tables read on 21 December 2026, with a trend against a reference level, a strip plot, before-and-after dots, small multiples and shares.

```sh
scripts/ar report examples/electricity-prices-europe/findings.json ../preview/electricity-prices-europe.html
```

With the cover and two illustrations, which Claude drew as vectors:

```sh
scripts/ar report examples/electricity-prices-europe/findings.json ../preview/electricity-prices-europe.html --pictures examples/electricity-prices-europe/pictures.json
```

An alternative cover in the Near Twins engraving style starts from the plain drawing `pictures/meter.svg`:

```sh
scripts/ar picture examples/electricity-prices-europe/pictures/meter.svg ../preview/meter --engrave both
```

Prices are in current euro, without an adjustment for inflation. Ireland and the Netherlands are missing from the shares figure because their allowances exceeded their taxes in 2025. An agent read the tables; no person has confirmed the deciding claims yet.
