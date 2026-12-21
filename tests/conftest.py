import json
from pathlib import Path

import duckdb
import pytest
from electiondata_mcp.lake import Lake

DATA = Path(__file__).resolve().parent / "data"
PKG = Path(__file__).resolve().parent.parent / "src" / "electiondata_mcp"
CATALOGUE = json.loads((PKG / "catalogue.json").read_text())
PAGES = json.loads((PKG / "pages.json").read_text())
LIVE_AUDIT_TIMEOUT_S = 120
URL_TO_LOCAL = {
    e["parquet"]: str(DATA / f"{e['name']}.parquet")
    for e in CATALOGUE
    if (DATA / f"{e['name']}.parquet").exists()
}


def make_lake(**kw) -> Lake:
    return Lake(
        CATALOGUE,
        url_map=lambda u: URL_TO_LOCAL.get(u, u),
        extra_allowed_dirs=[str(DATA) + "/"],
        **kw,
    )


@pytest.fixture(scope="session")
def lake() -> Lake:
    return make_lake()


@pytest.fixture(scope="session")
def catalogue() -> list[dict]:
    return CATALOGUE


@pytest.fixture(scope="session")
def pages() -> dict:
    return PAGES


PENDING = {
    "headline_ballots": "0 AS votes, NULL::DOUBLE AS votes_perc, 1 AS rank, 'pending' AS result",
    "headline_stats": "0 AS ballots_issued, 0 AS ballots_not_returned, 0 AS votes_rejected, 0 AS votes_valid, 0 AS majority, "
    "NULL::DOUBLE AS voter_turnout, NULL::DOUBLE AS majority_perc, NULL::DOUBLE AS votes_rejected_perc, NULL::DOUBLE AS ballots_not_returned_perc",
}


@pytest.fixture(scope="session")
def pending_lake(tmp_path_factory) -> Lake:
    d = tmp_path_factory.mktemp("pending")
    local = dict(URL_TO_LOCAL)
    for name, cols in PENDING.items():
        src, dst = (DATA / f"{name}.parquet").as_posix(), (d / f"{name}.parquet").as_posix()
        duckdb.execute(
            f"""COPY (SELECT * FROM '{src}' UNION ALL
                SELECT * REPLACE ('SE-16' AS election, DATE '2028-08-12' AS date, {cols}) FROM '{src}' WHERE election = 'SE-15' AND state = 'Selangor')
            TO '{dst}' (FORMAT parquet)"""
        )
        local[next(e["parquet"] for e in CATALOGUE if e["name"] == name)] = str(d / f"{name}.parquet")
    return Lake(CATALOGUE, url_map=lambda u: local.get(u, u), extra_allowed_dirs=[str(DATA) + "/", str(d) + "/"])
