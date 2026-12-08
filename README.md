# Bringing the Fabs Home: Chip Exports, Pollution and the CHIPS Acts

Econ 415 (Environmental Economics) data project, University of Illinois, Fall 2026.

Time-series analysis of world integrated-circuit exports (HS 8542), 1988–2024, used to ask two questions:

1. Have the U.S. CHIPS and Science Act (2022) and the European Chips Act (2023) changed where chips are made?
2. What has the shift in where chips are made done to the pollution behind them?

## Key findings (1997–2024)

| | Trend per year | Significant? |
|---|---|---|
| World chip exports | +7.2% | Yes (p < 0.01) |
| U.S. chip exports | +0.3% | No (Newey-West p = 0.48) |
| EU-27 chip exports | +2.4% | Yes (p < 0.01) |
| U.S. share of world exports | −0.73 points | Yes (p < 0.01) |
| Taiwan + South Korea + China share | +1.19 points | Yes (p < 0.01) |

- The U.S. share of world chip exports fell from 21.8% (1997) to 4.9% (2024). A dummy for the two post-CHIPS years is not significant, consistent with the multi-year lag between funding a fab and producing from it.
- Weighted by chip export shares, the carbon intensity of the electricity behind chip production fell only 3.5% from 2000 to 2024 (519 to 501 g CO2/kWh). With the 2000 export mix it would have fallen 23% (to 399). The shift of production to Taiwan, China and South Korea cancelled most of the grid cleanup, which is the composition effect in the pollution haven framework.

## Figures

![World chip exports](figures/fig1.png)
![Chip exports by major producer](figures/fig2.png)
![Chip exports per capita](figures/fig3.png)
![Shares of world chip exports](figures/fig4.png)
![Carbon intensity of the electricity behind chip production](figures/fig5.png)

## Files

| File | What it is |
|---|---|
| `chips_analysis.py` | Downloads the data, builds the dataset, draws the figures, runs the regressions and the pollution decomposition |
| `chip_exports.csv` | Cleaned annual dataset: totals, per capita and shares, 1988–2024 |
| `fig5_data.csv` | Grid carbon intensity by producer and the export-weighted series behind Figure 5 |
| `table1.csv`, `table1.txt` | Time-trend regression results (Table 1) |
| `figures/` | Figures 1–5 |

## Run it

```bash
pip install -r requirements.txt
python chips_analysis.py              # full run: downloads Comtrade + World Bank (~3 min), then everything else
python chips_analysis.py --from-csv   # skip the Comtrade download and start from chip_exports.csv
```

The script also prints the robustness checks reported in the paper: Durbin-Watson statistics and Newey-West standard errors, the post-CHIPS dummy, log-trend growth for Taiwan, South Korea, China and Japan, and the Taiwan + South Korea + China export share.

## Methods

- Trend regressions: OLS of ln(exports) or export share on t = years since 1997 (N = 28), with Newey-West (HAC, 2 lags) standard errors as a check for autocorrelation.
- Pollution decomposition: carbon intensity of electricity for the U.S., EU-27, Taiwan, China, South Korea and Japan, weighted by each economy's share of their combined chip exports. "Actual mix" uses each year's shares. "Fixed 2000 mix" holds the 2000 shares constant. The gap between them is the composition effect.

## Data sources

- United Nations Statistics Division. UN Comtrade database, HS 8542 exports to World, all reporters, 1988–2024. https://comtradeplus.un.org/
- World Bank. World Development Indicators: population (SP.POP.TOTL) and income classifications. https://databank.worldbank.org/source/world-development-indicators
- Our World in Data. Energy dataset (carbon intensity of electricity, from Ember and the Energy Institute). https://github.com/owid/energy-data

## Notes on the data

- Values are nominal US$ (free on board). Exports are recorded where chips leave customs, so assembly hubs (Malaysia, Philippines) and re-export hubs (Hong Kong, Singapore) are included.
- Taiwan appears in UN data as "Other Asia, nes" (code 490) and is labeled Taiwan here. It first reports in 1997, which is why the main analysis starts in 1997.
- Reporting coverage grows from 10 economies (1988) to about 150 (2006 onward). 2024 is preliminary (131 reporters).
- Known reporting breaks: Singapore 2005–2006, Malaysia 2008, and the 2007 HS revision.
- The six economies in the pollution decomposition account for 55–70% of world chip exports.
