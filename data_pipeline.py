# data_pipeline.py
# Runs the whole data pipeline:
#   Part 1: get data from the API (or load the saved copy)
#   Part 2: clean the data with pandas
#   Part 3: save it into a SQLite database (openalex.db)
#
# Run:  python data_pipeline.py            -> uses saved data if it exists
#       python data_pipeline.py --refresh  -> downloads new data from the API

import os
import sys
import json
import sqlite3

import numpy as np
import pandas as pd

from fetch_openalex import get_yearly_counts, get_papers, parse_papers

RAW_FILE = "data/raw_works.json"
COUNTS_FILE = "data/yearly_counts.json"
DB_FILE = "openalex.db"

START_YEAR = 2015
END_YEAR = 2025
CHATGPT_YEAR = 2023   # ChatGPT came out in Nov 2022, so 2023 is the first full year
THIS_YEAR = pd.Timestamp.today().year


# ---------------- Part 1: load or download ----------------

def load_data():
    if os.path.exists(RAW_FILE) and os.path.exists(COUNTS_FILE) and "--refresh" not in sys.argv:
        print("Loading saved data from the data folder...")
        with open(RAW_FILE, encoding="utf-8") as f:
            papers = json.load(f)
        with open(COUNTS_FILE) as f:
            counts = json.load(f)
    else:
        print("Downloading data from OpenAlex...")
        os.makedirs("data", exist_ok=True)
        counts = get_yearly_counts()
        papers = get_papers()
        with open(COUNTS_FILE, "w") as f:
            json.dump(counts, f)
        with open(RAW_FILE, "w", encoding="utf-8") as f:
            json.dump(papers, f, ensure_ascii=False)
    return papers, counts


# ---------------- Part 2: cleaning ----------------

def clean_works(works):
    print("works before cleaning:", len(works))

    # 1. remove duplicate papers
    works = works.drop_duplicates(subset="work_id")

    # 2. missing values
    # a paper without a title or year can't go in my charts, so I delete it
    works = works.dropna(subset=["title", "publication_year"]).copy()
    # missing citation count -> I assume 0 citations
    works["cited_by_count"] = works["cited_by_count"].fillna(0)
    # missing open access info -> I count it as not open access
    works["is_oa"] = works["is_oa"] == True
    works["oa_status"] = works["oa_status"].fillna("unknown")
    works["source_name"] = works["source_name"].fillna("Unknown source")

    # 3. clean up text (remove extra spaces and line breaks)
    works["title"] = works["title"].str.strip().str.replace(r"\s+", " ", regex=True)
    works["source_name"] = works["source_name"].str.strip()
    works["oa_status"] = works["oa_status"].str.lower()

    # 4. set the right data types
    works["publication_year"] = works["publication_year"].astype(int)
    works["cited_by_count"] = works["cited_by_count"].astype(int)
    works["publication_date"] = pd.to_datetime(works["publication_date"], errors="coerce")
    # if the date is missing, I use January 1st of the publication year
    jan_first = pd.to_datetime(works["publication_year"].astype(str) + "-01-01")
    works["publication_date"] = works["publication_date"].fillna(jan_first)

    # 5. remove records I don't need
    works = works[(works["publication_year"] >= START_YEAR) & (works["publication_year"] <= END_YEAR)]
    works = works[works["title"].str.len() > 10].copy()   # removes very short titles like "Editorial"

    # 6. new columns (calculated on the whole column at once, no loops)
    works["era"] = np.where(works["publication_year"] >= CHATGPT_YEAR, "Post-ChatGPT", "Pre-ChatGPT")
    years_out = THIS_YEAR - works["publication_year"] + 1
    works["citations_per_year"] = (works["cited_by_count"] / years_out).round(2)

    print("works after cleaning:", len(works))
    return works


def clean_authors(authors):
    authors = authors.drop_duplicates(subset="author_id")   # same author appears on many papers
    authors = authors.dropna(subset=["display_name"]).copy()
    authors["display_name"] = authors["display_name"].str.strip()
    return authors


def clean_institutions(institutions):
    institutions = institutions.drop_duplicates(subset="inst_id").copy()
    institutions["name"] = institutions["name"].str.strip()
    institutions["country_code"] = institutions["country_code"].str.upper()
    institutions["inst_type"] = institutions["inst_type"].str.lower()
    # if country is missing I leave it empty (I don't want to guess)
    return institutions


def clean_authorships(authorships, works, authors):
    authorships = authorships.drop_duplicates()
    # only keep links to papers and authors that are still in my cleaned tables
    authorships = authorships[authorships["work_id"].isin(works["work_id"])]
    authorships = authorships[authorships["author_id"].isin(authors["author_id"])]
    return authorships


def add_team_info(works, authorships, institutions):
    # split-apply-combine with groupby:
    # how many authors and how many countries worked on each paper
    n_authors = authorships.groupby("work_id")["author_id"].nunique()

    with_country = authorships.merge(institutions[["inst_id", "country_code"]], on="inst_id", how="left")
    n_countries = with_country.groupby("work_id")["country_code"].nunique()

    works["n_authors"] = works["work_id"].map(n_authors).fillna(0).astype(int)
    works["n_countries"] = works["work_id"].map(n_countries).fillna(0).astype(int)
    works["is_international"] = works["n_countries"] > 1
    return works


def clean_counts(counts):
    counts = counts.drop_duplicates(subset="publication_year").sort_values("publication_year")
    counts = counts[(counts["publication_year"] >= START_YEAR) & (counts["publication_year"] <= END_YEAR)].copy()
    # growth from the year before, in %
    counts["growth_pct"] = (counts["n_papers_total"].pct_change() * 100).round(1)
    counts["era"] = np.where(counts["publication_year"] >= CHATGPT_YEAR, "Post-ChatGPT", "Pre-ChatGPT")
    counts = counts.reset_index(drop=True)
    return counts


# ---------------- Part 3: SQLite database ----------------

# My table design. works, authors and institutions are connected by the authorships table.
# yearly_counts has the real total number of papers per year.
SCHEMA = """
DROP TABLE IF EXISTS authorships;
DROP TABLE IF EXISTS works;
DROP TABLE IF EXISTS authors;
DROP TABLE IF EXISTS institutions;
DROP TABLE IF EXISTS yearly_counts;

CREATE TABLE yearly_counts (
    publication_year  INTEGER PRIMARY KEY,
    n_papers_total    INTEGER NOT NULL,
    growth_pct        REAL,
    era               TEXT
);

CREATE TABLE works (
    work_id            TEXT PRIMARY KEY,
    title              TEXT NOT NULL,
    publication_year   INTEGER NOT NULL,
    publication_date   TEXT,
    type               TEXT,
    cited_by_count     INTEGER NOT NULL,
    is_oa              INTEGER,
    oa_status          TEXT,
    source_name        TEXT,
    era                TEXT,
    citations_per_year REAL,
    n_authors          INTEGER,
    n_countries        INTEGER,
    is_international   INTEGER
);

CREATE TABLE authors (
    author_id     TEXT PRIMARY KEY,
    display_name  TEXT NOT NULL
);

CREATE TABLE institutions (
    inst_id       TEXT PRIMARY KEY,
    name          TEXT,
    country_code  TEXT,
    inst_type     TEXT
);

CREATE TABLE authorships (
    work_id          TEXT NOT NULL REFERENCES works(work_id),
    author_id        TEXT NOT NULL REFERENCES authors(author_id),
    inst_id          TEXT REFERENCES institutions(inst_id),
    author_position  TEXT
);
"""


def save_to_database(counts, works, authors, institutions, authorships):
    works = works.copy()
    works["publication_date"] = works["publication_date"].dt.strftime("%Y-%m-%d")   # SQLite stores dates as text

    conn = sqlite3.connect(DB_FILE)
    conn.executescript(SCHEMA)
    counts.to_sql("yearly_counts", conn, if_exists="append", index=False)
    works.to_sql("works", conn, if_exists="append", index=False)
    authors.to_sql("authors", conn, if_exists="append", index=False)
    institutions.to_sql("institutions", conn, if_exists="append", index=False)
    authorships.to_sql("authorships", conn, if_exists="append", index=False)
    conn.commit()
    conn.close()
    print("Saved everything to", DB_FILE)


# SQL queries my Dash app will use (the ? are filled in with the year range)
QUERIES = {
    "papers_per_year": """
        SELECT publication_year, n_papers_total, growth_pct, era
        FROM yearly_counts
        WHERE publication_year BETWEEN ? AND ?
        ORDER BY publication_year
    """,
    "papers_by_country": """
        SELECT i.country_code, COUNT(DISTINCT w.work_id) AS n_papers
        FROM works w
        JOIN authorships a ON w.work_id = a.work_id
        JOIN institutions i ON a.inst_id = i.inst_id
        WHERE w.publication_year BETWEEN ? AND ?
          AND i.country_code IS NOT NULL
        GROUP BY i.country_code
        ORDER BY n_papers DESC
    """,
    "top_institutions": """
        SELECT i.name, i.country_code,
               COUNT(DISTINCT w.work_id) AS n_papers,
               AVG(w.cited_by_count) AS avg_citations,
               COUNT(DISTINCT a.author_id) AS n_authors
        FROM works w
        JOIN authorships a ON w.work_id = a.work_id
        JOIN institutions i ON a.inst_id = i.inst_id
        WHERE w.publication_year BETWEEN ? AND ?
        GROUP BY i.inst_id
        ORDER BY n_papers DESC
        LIMIT 20
    """,
}


def test_queries():
    # check that the database works by running each query once
    conn = sqlite3.connect(DB_FILE)
    for name in QUERIES:
        result = pd.read_sql_query(QUERIES[name], conn, params=(START_YEAR, END_YEAR))
        print("\n---", name, "---")
        print(result.head())
    conn.close()


# ---------------- run everything ----------------

if __name__ == "__main__":
    # Part 1
    papers, counts = load_data()
    works, authors, institutions, authorships = parse_papers(papers)

    # Part 2: put everything into DataFrames and clean
    works = clean_works(pd.DataFrame(works))
    authors = clean_authors(pd.DataFrame(authors))
    institutions = clean_institutions(pd.DataFrame(institutions))
    authorships = clean_authorships(pd.DataFrame(authorships), works, authors)
    works = add_team_info(works, authorships, institutions)
    counts = clean_counts(pd.DataFrame(counts))

    print("\nPapers per year (all matching papers):")
    print(counts)

    # quick comparison before vs after ChatGPT (using my top-cited sample)
    summary = works.groupby("era").agg(
        papers=("work_id", "count"),
        median_citations=("cited_by_count", "median"),
        share_open_access=("is_oa", "mean"),
        share_international=("is_international", "mean"),
    )
    print("\nBefore vs after ChatGPT:")
    print(summary.round(2))

    # Part 3
    save_to_database(counts, works, authors, institutions, authorships)
    test_queries()
