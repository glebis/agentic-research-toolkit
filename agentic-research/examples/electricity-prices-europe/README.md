# Household electricity prices in Europe: choosing a planning figure

What price per kilowatt-hour should a household budget for? The file answers from two Eurostat tables read on 21 December 2026, with a trend against a reference level, a strip plot, before-and-after dots, small multiples and shares.

```sh
scripts/ar report examples/electricity-prices-europe/findings.json ../preview/electricity-prices-europe.html
```

With a cover and two illustrations that Claude drew as a woodcut, after Félix Vallotton's *Money* (1898):

```sh
scripts/ar report examples/electricity-prices-europe/findings.json ../preview/electricity-prices-europe.html --pictures examples/electricity-prices-europe/pictures-woodcut.json
```

`pictures-woodcut-red.json` prints the same woodcut in red and white. In both, the parts of each picture drift apart slightly as you scroll.

`pictures-patent.json` holds the same subject as a patent drawing, after US patents 419,367 (Shallenberger's meter, 1890), 448,676 (lamps on a line, 1891), 159,124 (a ratchet, 1875) and 223,898 (Edison's lamp, 1880). `pictures.json` is a fine engraving that Codex made through `ar picture --with codex`.

`pictures-near-twins.json` and `pictures-paper-cut.json` hold two earlier sets that Claude drew for an upright cover, so their covers are now cropped. To engrave a drawing again:

```sh
scripts/ar picture examples/electricity-prices-europe/pictures/meter.svg examples/electricity-prices-europe/pictures/meter --engrave daylight --no-paper
```

`staged.html` tells the same findings as a staged report, in red and white, where one lamp on the wire is one cent. Claude drew its pictures; two of them are the woodcut's, in red:

```sh
scripts/ar stage examples/electricity-prices-europe/staged.html examples/electricity-prices-europe/findings.json ../preview/electricity-prices-staged.html
```

Prices are in current euro, without an adjustment for inflation. Ireland and the Netherlands are missing from the shares figure because their allowances exceeded their taxes in 2025. An agent read the tables; no person has confirmed the deciding claims yet.
