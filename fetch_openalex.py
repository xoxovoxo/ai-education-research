# fetch_openalex.py
# Part 1: Getting data from the OpenAlex API
#
# My topic: research papers about AI in education (2015-2025).
# The API key is stored in a .env file (or Colab Secrets), not in this code.

import os
import json
import time

import requests
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.getenv("OPENALEX_API_KEY")

URL = "https://api.openalex.org/works"

# How I define my topic:
# an education word has to be in the TITLE,
# and an AI word has to be in the title or abstract.
EDU_WORDS = "education|student|students|teaching|classroom|tutoring|learners"
AI_WORDS = '"artificial intelligence"|"machine learning"|ChatGPT|"intelligent tutoring"|"generative AI"'
MY_FILTER = "title.search:" + EDU_WORDS + ",title_and_abstract.search:" + AI_WORDS + ",type:article"

START_YEAR = 2015
END_YEAR = 2025
PAPERS_PER_YEAR = 300   # I keep the 300 most cited papers from each year

# only ask for the fields I need
FIELDS = "id,title,publication_year,publication_date,type,cited_by_count,open_access,primary_location,authorships"


def check_key():
    if API_KEY is None or API_KEY == "":
        raise Exception("No API key found. Add OPENALEX_API_KEY to your .env file or Colab Secrets.")


def call_api(params):
    # Sends one request. Tries up to 5 times if the API is busy.
    for attempt in range(5):
        try:
            response = requests.get(URL, params=params, timeout=30)
        except requests.exceptions.RequestException as e:
            print("Connection problem:", e)
            time.sleep(2 ** attempt)
            continue

        if response.status_code == 200:
            return response.json()
        elif response.status_code == 429 or response.status_code >= 500:
            # 429 = too many requests, 500+ = server problem -> wait and try again
            print("Status", response.status_code, "- waiting and trying again...")
            time.sleep(2 ** attempt)
        else:
            # errors like 400 (bad request) or 403 (bad key) won't fix themselves
            raise Exception(f"Request failed with status {response.status_code}: {response.text[:200]}")

    raise Exception("The API kept failing after 5 tries.")


def get_yearly_counts():
    # How many papers match my topic in each year (all of them, not just my sample).
    # group_by gives the counts in one request.
    check_key()
    params = {
        "filter": MY_FILTER + f",publication_year:{START_YEAR}-{END_YEAR}",
        "group_by": "publication_year",
        "api_key": API_KEY,
    }
    data = call_api(params)

    counts = []
    for group in data["group_by"]:
        counts.append({"publication_year": int(group["key"]), "n_papers_total": group["count"]})
    print("Total matching papers:", sum(c["n_papers_total"] for c in counts))
    return counts


def get_papers():
    # For each year, get the most cited papers, 200 per page.
    # OpenAlex uses a "cursor" to move to the next page.
    check_key()
    all_papers = []

    for year in range(START_YEAR, END_YEAR + 1):
        params = {
            "filter": MY_FILTER + f",publication_year:{year}",
            "sort": "cited_by_count:desc",
            "select": FIELDS,
            "per_page": 200,
            "cursor": "*",
            "api_key": API_KEY,
        }
        year_papers = []

        while params["cursor"] is not None and len(year_papers) < PAPERS_PER_YEAR:
            data = call_api(params)
            results = data["results"]
            if len(results) == 0:
                break
            year_papers = year_papers + results
            params["cursor"] = data["meta"]["next_cursor"]
            time.sleep(0.2)   # small pause so I don't send requests too fast

        year_papers = year_papers[:PAPERS_PER_YEAR]
        all_papers = all_papers + year_papers
        print(year, "->", len(year_papers), "papers")

    print("Total papers downloaded:", len(all_papers))
    return all_papers


def short_id(url):
    # "https://openalex.org/W12345" -> "W12345"
    return url.split("/")[-1]


def parse_papers(papers):
    # The JSON is nested: each paper has a list of authors,
    # and each author has a list of institutions.
    # Here I turn it into 4 flat lists, one for each database table.
    works = []
    authors = []
    institutions = []
    authorships = []   # links papers, authors and institutions together

    for paper in papers:
        work_id = short_id(paper["id"])

        # some fields can be None, so I use "or {}" to avoid errors
        open_access = paper.get("open_access") or {}
        location = paper.get("primary_location") or {}
        source = location.get("source") or {}

        works.append({
            "work_id": work_id,
            "title": paper.get("title"),
            "publication_year": paper.get("publication_year"),
            "publication_date": paper.get("publication_date"),
            "type": paper.get("type"),
            "cited_by_count": paper.get("cited_by_count"),
            "is_oa": open_access.get("is_oa"),
            "oa_status": open_access.get("oa_status"),
            "source_name": source.get("display_name"),
        })

        for authorship in paper.get("authorships") or []:
            author = authorship.get("author") or {}
            if author.get("id") is None:
                continue
            author_id = short_id(author["id"])
            authors.append({"author_id": author_id, "display_name": author.get("display_name")})

            inst_list = authorship.get("institutions") or []

            # author with no institution listed: still keep the link to the paper
            if len(inst_list) == 0:
                authorships.append({
                    "work_id": work_id,
                    "author_id": author_id,
                    "inst_id": None,
                    "author_position": authorship.get("author_position"),
                })

            for inst in inst_list:
                if inst.get("id") is None:
                    continue
                inst_id = short_id(inst["id"])
                institutions.append({
                    "inst_id": inst_id,
                    "name": inst.get("display_name"),
                    "country_code": inst.get("country_code"),
                    "inst_type": inst.get("type"),
                })
                authorships.append({
                    "work_id": work_id,
                    "author_id": author_id,
                    "inst_id": inst_id,
                    "author_position": authorship.get("author_position"),
                })

    # duplicates (same author on many papers) are removed later with pandas
    return works, authors, institutions, authorships


# Run this file on its own to test Part 1
if __name__ == "__main__":
    os.makedirs("data", exist_ok=True)

    counts = get_yearly_counts()
    with open("data/yearly_counts.json", "w") as f:
        json.dump(counts, f)

    papers = get_papers()
    with open("data/raw_works.json", "w", encoding="utf-8") as f:
        json.dump(papers, f, ensure_ascii=False)

    works, authors, institutions, authorships = parse_papers(papers)
    print("works:", len(works))
    print("authors:", len(authors))
    print("institutions:", len(institutions))
    print("authorships:", len(authorships))
