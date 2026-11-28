"""GASTAT population estimates: the newest official total of the kingdom, by sex and five-year age group.

GASTAT publishes the estimate for mid-year (reference date 1 July) for the kingdom only: the publication has no
table by region. The 2024 file also repeats the 2023 estimate.
"""

from __future__ import annotations

import re

from ..core.source import Source, SourceInfo
from .energy_common import xlsx_sheets

# One workbook per release; each holds the kingdom by nationality, sex and five-year age group. The newest release is
# the shown figure; the older ones give the series (the 2024 file also repeats 2023).
FILES = {
    "population_estimates_2025_en.xlsx": "https://www.stats.gov.sa/documents/20117/2435273/"
    "Population_Estimates_Statistics_2025_EN_fixed_3682282",
    "population_estimates_2024_en.xlsx": "https://www.stats.gov.sa/documents/20117/2435273/"
    "Population_Estimates_Statistics_2024_EN.xlsx_fixed_2514649/6703cee3-3703-18e0-fc1b-956a76d75847",
}
REFERENCE_DAY = "07-01"  # mid-year, per the GASTAT methodology report


def _band(label: str) -> str | None:
    """'0-4' -> '0_4', '80+' -> '80Plus' (the keys of the COD-PS age bands)."""
    s = str(label).strip()
    m = re.fullmatch(r"(\d+)\s*-\s*(\d+)", s)
    if m:
        return f"{m.group(1)}_{m.group(2)}"
    m = re.fullmatch(r"(\d+)\s*\+", s)
    return f"{m.group(1)}Plus" if m else None


def parse_estimates(rows: list[list]) -> dict[int, dict]:
    """{year: {population, male, female, saudi, non_saudi, ages: {band: total}}} from the sheet rows.

    One row names the column groups ("Saudi 2025", "Non-Saudi 2025", "Total"; the 2024 file adds a year to each and
    repeats 2023), each three columns wide (Female, Male, Total) after the age-group column. A group without a year
    takes the year of the group before it.
    """
    head = next(r for r in rows if any(isinstance(c, str) and re.match(r"(Non-)?Saudi \d{4}", c.strip()) for c in r if c))
    groups, year = [], None
    for c in head:
        if not isinstance(c, str) or not c.strip() or c.strip().lower() == "age group":
            continue
        m = re.fullmatch(r"(Saudi|Non-Saudi|Total)(?: (\d{4}))?", c.strip())
        if not m:
            raise ValueError(f"population estimates: unknown column group {c!r}")
        year = int(m.group(2)) if m.group(2) else year
        groups.append((m.group(1), year))
    out: dict[int, dict] = {}
    for g, (kind, year) in enumerate(groups):
        f_col, m_col, t_col = 1 + 3 * g, 2 + 3 * g, 3 + 3 * g
        rec = out.setdefault(year, {"ages": {}})
        for r in rows:
            if not r or r[0] is None:
                continue
            label = str(r[0]).strip()
            if label.lower() == "total":
                if kind == "Total":
                    rec.update(population=int(r[t_col]), female=int(r[f_col]), male=int(r[m_col]))
                else:
                    rec["saudi" if kind == "Saudi" else "non_saudi"] = int(r[t_col])
            elif kind == "Total" and _band(label):
                rec["ages"][_band(label)] = int(r[t_col])
    return out


class SaStatsEstimates(Source):
    info = SourceInfo(
        id="sa_stats_estimates",
        title="Population Estimates Statistics 2025 and 2024 (mid-year, the kingdom by sex and age)",
        publisher="General Authority for Statistics (GASTAT), Kingdom of Saudi Arabia",
        homepage="https://www.stats.gov.sa/en/statistics-tabs?tab=436312&category=2366987",
        license="GASTAT terms of use: the data may be copied, published, adapted and reused; trademarks and logos "
        "excluded (https://www.stats.gov.sa/en/use-policy).",
        description="Estimated residents of the kingdom on 1 July 2025 (37,081,104), 2024 and 2023, Saudi and "
        "non-Saudi, by sex and five-year age group. The 2025 figure is the newest official total. GASTAT publishes it for the "
        "kingdom only, so the regions, governorates and cities keep the census count of 2022-05-10.",
        used_for=["Population of the kingdom (top bar, People advisor), its sex ratio and median age"],
    )

    def fetch(self, force=False):
        for name, url in FILES.items():
            self.download(url, name, force=force, expect_binary=True)

    def process(self):
        years: dict[int, dict] = {}
        for name in sorted(FILES):  # older release first: a newer file overrides a repeated year
            rows = next(iter(xlsx_sheets(self.raw_dir / name).values()))
            years.update(parse_estimates(rows))
        last = max(years)
        for y, rec in years.items():
            if sum(rec["ages"].values()) != rec["population"] or rec["male"] + rec["female"] != rec["population"]:
                raise ValueError(f"population estimate {y}: age groups or sexes do not add up to the total")
        print(f"    estimates {sorted(years)}: {last} total {years[last]['population']:,}")
        return {
            "vintage": f"GASTAT Population Estimates Statistics {last} (mid-year, reference date {last}-{REFERENCE_DAY})",
            "_files": sorted(FILES),
            "reference_day": REFERENCE_DAY,
            "last_year": last,
            "years": {str(y): years[y] for y in sorted(years)},
        }
