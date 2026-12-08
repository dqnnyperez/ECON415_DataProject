"""
Econ 415 data project: integrated-circuit (HS 8542) exports, 1988-2024.

Reproduces every number, figure and table in the paper:
  1. download  - pulls chip exports from UN Comtrade and population / income
                 groups from the World Bank, saves raw files to ./raw/
  2. build     - turns the raw files into chip_exports.csv (totals, per capita, shares)
  3. figures   - draws figures/fig1.png ... fig4.png
  4. regress   - runs the time-trend regressions (OLS + Newey-West), writes
                 table1.csv / table1.txt, plus the robustness checks in the paper
  5. pollution - pulls grid carbon intensity from Our World in Data, computes the
                 export-weighted carbon intensity of chip production, draws figures/fig5.png

Usage:
  python chips_analysis.py             # run everything (download takes ~3 minutes)
  python chips_analysis.py --no-download   # reuse ./raw/ files
  python chips_analysis.py --from-csv      # skip download and build; use chip_exports.csv

Requires: pip install pandas numpy matplotlib statsmodels requests
Data: UN Comtrade, World Bank WDI, Our World in Data energy dataset (Ember / Energy Institute)
"""

import argparse
import json
import os
import time

import numpy as np
import pandas as pd

RAW = "raw"
FIG_DIR = "figures"
CSV = "chip_exports.csv"
FIRST_YEAR, LAST_YEAR = 1988, 2024
START = 1997  # first year Taiwan reports; start of the main analysis window

COMTRADE_REF = "https://comtradeapi.un.org/files/v1/app/reference/Reporters.json"
COMTRADE_URL = ("https://comtradeapi.un.org/public/v1/preview/C/A/HS"
                "?period={year}&cmdCode=8542&flowCode=X&partnerCode=0")
WB_COUNTRIES = "https://api.worldbank.org/v2/country?format=json&per_page=400"
WB_POP = ("https://api.worldbank.org/v2/country/all/indicator/SP.POP.TOTL"
          f"?format=json&per_page=20000&date={FIRST_YEAR}:{LAST_YEAR}")

OWID_ENERGY = "https://raw.githubusercontent.com/owid/energy-data/master/owid-energy-data.csv"

TAIWAN = 490  # Comtrade code for "Other Asia, nes" = Taiwan
EU27 = ("AUT BEL BGR HRV CYP CZE DNK EST FIN FRA DEU GRC HUN IRL ITA LVA LTU "
        "LUX MLT NLD POL PRT ROU SVK SVN ESP SWE").split()


# ---------------------------------------------------------------- 1. download
def get_json(url, tries=6):
    import requests
    for i in range(tries):
        r = requests.get(url, timeout=60)
        if r.status_code == 429:          # Comtrade public API rate limit
            time.sleep(5 * (i + 1))
            continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError(f"Gave up on {url}")


def download():
    os.makedirs(RAW, exist_ok=True)
    json.dump(get_json(COMTRADE_REF)["results"], open(f"{RAW}/reporters.json", "w"))
    exports = {}
    for y in range(FIRST_YEAR, LAST_YEAR + 1):
        data = get_json(COMTRADE_URL.format(year=y)).get("data", [])
        exports[y] = [[d["reporterCode"], d["primaryValue"]] for d in data]
        print(f"Comtrade {y}: {len(data)} reporters")
        time.sleep(3)                     # stay under the public rate limit
    json.dump(exports, open(f"{RAW}/comtrade_8542.json", "w"))
    json.dump(get_json(WB_COUNTRIES)[1], open(f"{RAW}/wb_countries.json", "w"))
    json.dump(get_json(WB_POP)[1], open(f"{RAW}/wb_population.json", "w"))


# ---------------------------------------------------------------- 2. build
def build():
    reps = json.load(open(f"{RAW}/reporters.json"))
    iso = {r["reporterCode"]: r["reporterCodeIsoAlpha3"] for r in reps}
    is_group = {r["reporterCode"]: r["isGroup"] for r in reps}
    exports = {int(k): v for k, v in json.load(open(f"{RAW}/comtrade_8542.json")).items()}
    income = {c["id"]: c["incomeLevel"]["id"] for c in json.load(open(f"{RAW}/wb_countries.json"))}
    pop = {(p["countryiso3code"], int(p["date"])): p["value"]
           for p in json.load(open(f"{RAW}/wb_population.json")) if p["value"]}

    rows = []
    for y in range(FIRST_YEAR, LAST_YEAR + 1):
        # one value per reporter (keep the largest if a reporter appears twice);
        # drop regional groups except Taiwan, which Comtrade files as a group
        v = {}
        for code, val in exports.get(y, []):
            if is_group.get(code) and code != TAIWAN:
                continue
            v[code] = max(v.get(code, 0), val)
        b = lambda x: x / 1e9  # US$ -> billions
        hic = sum(val for c, val in v.items() if c == TAIWAN or income.get(iso.get(c)) == "HIC")
        world = sum(v.values())
        get = lambda c: b(v[c]) if c in v else np.nan
        eu = sum(val for c, val in v.items() if iso.get(c) in EU27)
        rows.append(dict(
            year=y, reporters=len(v), world=b(world), high_income=b(hic),
            low_mid_income=b(world - hic), usa=get(842), eu27=b(eu),
            taiwan=get(TAIWAN), china=get(156), korea=get(410), japan=get(392)))
    df = pd.DataFrame(rows)

    def per_cap(col, iso3):
        return [df.loc[i, col] * 1e9 / pop[(iso3, y)] if (iso3, y) in pop else np.nan
                for i, y in enumerate(df.year)]
    df["usa_pc"] = per_cap("usa", "USA")
    df["eu27_pc"] = per_cap("eu27", "EUU")
    df["china_pc"] = per_cap("china", "CHN")
    df["korea_pc"] = per_cap("korea", "KOR")
    df["world_pc"] = per_cap("world", "WLD")
    df["hic_pc"] = [df.loc[i, "high_income"] * 1e9 / (pop[("WLD", y)] - pop[("LMY", y)])
                    for i, y in enumerate(df.year)]
    df["lmy_pc"] = per_cap("low_mid_income", "LMY")
    df["usa_share"] = df.usa / df.world * 100
    df["eu_share"] = df.eu27 / df.world * 100
    df["lmy_share"] = df.low_mid_income / df.world * 100
    df.to_csv(CSV, index=False)
    print(f"Wrote {CSV}")
    return df


# ---------------------------------------------------------------- 3. figures
def figures(df):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    C = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 10, "lines.linewidth": 2,
        "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#9c9c9c",
        "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.8, "axes.axisbelow": True})
    CHIPS = 2022.6  # CHIPS and Science Act, August 2022

    def save(fig, name):
        fig.tight_layout()
        os.makedirs(FIG_DIR, exist_ok=True)
        fig.savefig(os.path.join(FIG_DIR, name), dpi=200)
        plt.close(fig)
        print(f"Wrote {FIG_DIR}/{name}")

    def end_labels(ax, d, items, offsets):
        for label, col in items:
            ax.annotate(label, (d.year.iloc[-1], d[col].iloc[-1]), xytext=(6, offsets.get(label, 0)),
                        textcoords="offset points", va="center", fontsize=8.5, color="#333")

    d = df[df.year >= START]

    # Figure 1: world total, with the incomplete-reporting years shaded
    fig, ax = plt.subplots(figsize=(7.5, 4))
    ax.plot(df.year, df.world, color=C[0], marker="o", ms=3)
    ax.axvspan(FIRST_YEAR, START - 0.5, color="#f0f0f0", zorder=0)
    ax.text(FIRST_YEAR + 0.4, 880, "Incomplete reporting\n(10–90 countries)", fontsize=8.5, color="#555")
    ax.axvline(CHIPS, color="#9c9c9c", ls="--", lw=1)
    ax.text(CHIPS - 0.2, 180, "CHIPS Act\n(Aug 2022)", fontsize=8.5, ha="right", color="#555")
    ax.set_xlabel("Year")
    ax.set_ylabel("Exports (billions of current US$)")
    ax.set_title("Figure 1. World integrated-circuit exports (HS 8542), 1988–2024", loc="left", fontsize=11)
    save(fig, "fig1.png")

    # Figure 2: major producers
    series = [("United States", "usa"), ("EU-27", "eu27"), ("Taiwan", "taiwan"),
              ("China", "china"), ("South Korea", "korea"), ("Japan", "japan")]
    fig, ax = plt.subplots(figsize=(7.5, 4.3))
    for i, (label, col) in enumerate(series):
        ax.plot(d.year, d[col], color=C[i], label=label)
    end_labels(ax, d, series, {"Japan": -3, "United States": 6, "EU-27": -5, "Taiwan": 7, "China": -7})
    ax.set_xlim(START, LAST_YEAR + 4)
    ax.axvline(CHIPS, color="#9c9c9c", ls="--", lw=1)
    ax.set_xlabel("Year")
    ax.set_ylabel("Exports (billions of current US$)")
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    ax.set_title("Figure 2. Integrated-circuit exports by major producer, 1997–2024", loc="left", fontsize=11)
    save(fig, "fig2.png")

    # Figure 3: per capita, log scale
    pc = [("United States", "usa_pc", C[0], "-"), ("EU-27", "eu27_pc", C[1], "-"),
          ("China", "china_pc", C[3], "-"), ("South Korea", "korea_pc", C[4], "-"),
          ("World", "world_pc", "#6b6b6b", "--")]
    fig, ax = plt.subplots(figsize=(7.5, 4.3))
    for label, col, color, ls in pc:
        ax.plot(d.year, d[col], color=color, ls=ls, label=label)
    end_labels(ax, d, [(l, c) for l, c, _, _ in pc],
               {"United States": 10, "World": 5, "China": -6, "EU-27": -17})
    ax.set_yscale("log")
    ax.set_xlim(START, LAST_YEAR + 4)
    ax.axvline(CHIPS, color="#9c9c9c", ls="--", lw=1)
    ax.set_xlabel("Year")
    ax.set_ylabel("Exports per person (current US$, log scale)")
    ax.legend(frameon=False, fontsize=8.5, loc="lower right")
    ax.set_title("Figure 3. Integrated-circuit exports per capita, 1997–2024", loc="left", fontsize=11)
    save(fig, "fig3.png")

    # Figure 4: shares of world exports
    fig, ax = plt.subplots(figsize=(7.5, 4))
    for label, col, color in [("United States", "usa_share", C[0]), ("EU-27", "eu_share", C[1]),
                              ("Low- & middle-income countries", "lmy_share", C[2])]:
        ax.plot(d.year, d[col], color=color, label=label)
    ax.axvline(CHIPS, color="#9c9c9c", ls="--", lw=1)
    ax.set_ylim(0, 32)
    ax.set_xlabel("Year")
    ax.set_ylabel("Share of world exports (%)")
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    ax.set_title("Figure 4. Shares of world integrated-circuit exports, 1997–2024", loc="left", fontsize=11)
    save(fig, "fig4.png")


# ---------------------------------------------------------------- 4. regressions
def regress(df):
    import statsmodels.api as sm

    d = df[df.year >= START].copy()
    d["t"] = d.year - START                 # t = 0 in 1997
    models = {
        "(1) ln World exports": np.log(d.world),
        "(2) ln U.S. exports": np.log(d.usa),
        "(3) ln EU exports": np.log(d.eu27),
        "(4) U.S. share (%)": d.usa_share,
    }
    stars = lambda p: "***" if p < 0.01 else "**" if p < 0.05 else "*" if p < 0.1 else ""
    table = {}
    for name, y in models.items():
        m = sm.OLS(y, sm.add_constant(d.t)).fit()
        b, se, p = m.params, m.bse, m.pvalues
        if name.startswith("(4)"):
            change = f"{b.t:+.2f} points"
        else:
            change = f"{(np.exp(b.t) - 1) * 100:+.1f}%"
        table[name] = {
            "t (years since 1997)": f"{b.t:.4f}{stars(p.t)}",
            "  (s.e.)": f"({se.t:.4f})",
            "Constant": f"{b.const:.3f}{stars(p.const)}",
            "  (s.e.) ": f"({se.const:.3f})",
            "R-squared": f"{m.rsquared:.3f}",
            "N": f"{int(m.nobs)}",
            "Implied change per year": change,
        }
    t1 = pd.DataFrame(table)
    t1.to_csv("table1.csv")
    with open("table1.txt", "w") as f:
        f.write("Table 1. Time-trend regressions, 1997-2024\n")
        f.write(t1.to_string())
        f.write("\nStandard errors in parentheses. *** p<0.01, ** p<0.05, * p<0.1\n")
    print(open("table1.txt").read())

    # Robustness check 1: autocorrelation. Durbin-Watson + Newey-West (HAC) errors
    from statsmodels.stats.stattools import durbin_watson
    print("Newey-West (HAC, 2 lags) check on the trend coefficient:")
    for name, y in models.items():
        m = sm.OLS(y, sm.add_constant(d.t)).fit()
        h = m.get_robustcov_results(cov_type="HAC", maxlags=2)
        print(f"  {name:22s} DW = {durbin_watson(m.resid):.2f}  "
              f"HAC se = {h.bse[1]:.4f}  t = {h.tvalues[1]:.2f}  p = {h.pvalues[1]:.4f}")

    # Robustness check 2: dummy for the two years after the CHIPS Act (2023-2024)
    d["post"] = (d.year >= 2023).astype(int)
    print("Post-CHIPS dummy (2023-2024), log exports with trend:")
    for name, col in [("United States", "usa"), ("EU-27", "eu27"), ("World", "world")]:
        m = sm.OLS(np.log(d[col]), sm.add_constant(d[["t", "post"]])).fit()
        print(f"  {name:14s} post = {m.params.post:+.3f}  (p = {m.pvalues.post:.2f})")

    # Same log trend for the Asian producers
    print("Log-trend growth, Asian producers:")
    for name, col in [("Taiwan", "taiwan"), ("South Korea", "korea"), ("China", "china"), ("Japan", "japan")]:
        m = sm.OLS(np.log(d[col]), sm.add_constant(d.t)).fit()
        print(f"  {name:12s} {(np.exp(m.params.t) - 1) * 100:+.1f}% per year  (p = {m.pvalues.t:.4f})")

    # Concentration: Taiwan + South Korea + China share of world exports
    d["top3_share"] = (d.taiwan + d.korea + d.china) / d.world * 100
    m = sm.OLS(d.top3_share, sm.add_constant(d.t)).fit()
    print("Taiwan + Korea + China share of world exports (%):")
    print("  " + ", ".join(f"{y}: {v:.1f}" for y, v in d.set_index("year").top3_share.loc[[1997, 2007, 2012, 2024]].items()))
    print(f"  trend = {m.params.t:+.2f} points per year (p = {m.pvalues.t:.4f})")


# ---------------------------------------------------------------- 5. pollution
def pollution(df):
    """Export-weighted carbon intensity of the electricity behind chip exports.

    Weights = each producer's share of the six economies' combined chip exports.
    'Actual' uses each year's shares; 'fixed 2000 shares' holds the 2000 mix constant.
    The gap between the two is the composition (pollution haven) effect, and the
    fall in the fixed-share line is the technique effect from cleaner grids.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    path = f"{RAW}/owid-energy-data.csv"
    if not os.path.exists(path):
        import requests
        os.makedirs(RAW, exist_ok=True)
        open(path, "wb").write(requests.get(OWID_ENERGY, timeout=120).content)
    e = pd.read_csv(path)

    names = {"United States": "usa", "European Union (27)": "eu27", "Taiwan": "taiwan",
             "China": "china", "South Korea": "korea", "Japan": "japan"}
    yrs = slice(2000, LAST_YEAR)
    ci = (e[e.country.isin(names)].pivot(index="year", columns="country", values="carbon_intensity_elec")
          .rename(columns=names).loc[yrs])
    x = df.set_index("year").loc[yrs, list(names.values())]
    w = x.div(x.sum(axis=1), axis=0)
    out = pd.DataFrame({"actual_mix": (w * ci).sum(axis=1),
                        "fixed_2000_mix": (w.loc[2000] * ci).sum(axis=1),
                        "six_economies_share_of_world_exports": x.sum(axis=1) / df.set_index("year").loc[yrs, "world"] * 100})
    pd.concat([ci.add_prefix("ci_"), out], axis=1).round(1).to_csv("fig5_data.csv")
    print("Export-weighted carbon intensity (g CO2/kWh):")
    print(out.loc[[2000, 2012, 2024]].round(1).to_string())

    C = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 10, "lines.linewidth": 2,
        "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#9c9c9c",
        "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.8, "axes.axisbelow": True})
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 4), sharey=True)
    labels = [("United States", "usa"), ("EU-27", "eu27"), ("Taiwan", "taiwan"),
              ("China", "china"), ("South Korea", "korea"), ("Japan", "japan")]
    for i, (lab, col) in enumerate(labels):
        a1.plot(ci.index, ci[col], color=C[i], label=lab)
    a1.set_title("Carbon intensity of electricity", loc="left", fontsize=10)
    a1.set_xlabel("Year")
    a1.set_ylabel("Grams of CO2 per kWh")
    a1.legend(frameon=False, fontsize=8, loc="lower left", ncol=2)
    a2.plot(out.index, out.actual_mix, color="#333333", label="Actual export mix")
    a2.plot(out.index, out.fixed_2000_mix, color="#9c9c9c", ls="--", label="If 2000 export mix had not changed")
    a2.fill_between(out.index, out.fixed_2000_mix, out.actual_mix, color="#f47230", alpha=0.15, lw=0)
    a2.text(2017, 462, "Composition\neffect", fontsize=8.5, color="#555")
    a2.set_title("Weighted by share of chip exports", loc="left", fontsize=10)
    a2.set_xlabel("Year")
    a2.legend(frameon=False, fontsize=8, loc="lower left")
    a1.set_ylim(150, 850)
    fig.suptitle("Figure 5. Carbon intensity of the electricity behind chip production, 2000–2024",
                 x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    os.makedirs(FIG_DIR, exist_ok=True)
    fig.savefig(os.path.join(FIG_DIR, "fig5.png"), dpi=200)
    plt.close(fig)
    print(f"Wrote {FIG_DIR}/fig5.png and fig5_data.csv")


# ---------------------------------------------------------------- main
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-download", action="store_true", help="reuse files in ./raw/")
    ap.add_argument("--from-csv", action="store_true", help=f"start from {CSV}")
    a = ap.parse_args()
    if a.from_csv:
        df = pd.read_csv(CSV)
    else:
        if not a.no_download:
            download()
        df = build()
    figures(df)
    regress(df)
    pollution(df)
