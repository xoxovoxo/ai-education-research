# How Fast Is AI in Education Research Growing?

An end-to-end data science pipeline that collects research papers on AI in education from the OpenAlex API, cleans them with pandas, stores them in a SQLite database, and presents them in an interactive Dash dashboard.

![Dashboard overview](dashboard1.png)

## Research questions

1. How has research on AI in education grown since 2015?
2. Did the growth change after ChatGPT was released (November 2022)?
3. Which countries and institutions produce the most-cited research in this area?

## Key findings

- **Research output exploded after ChatGPT.** About 40,400 matching papers were published from 2015 to 2025. Output went from 1,857 papers in 2022 to 4,183 in 2023, 9,973 in 2024 and 20,174 in 2025.
- **Growth more than tripled.** Yearly growth was about 30% in 2021–2022 and over 100% in every year from 2023 to 2025.
- **The US and China lead.** In the most-cited sample, the US (577 papers) and China (354) are far ahead, followed by the UK (196), India (151) and Hong Kong (146). Authors from 119 countries appear in the data.
- **Recent work is more open and more international.** In the sample, 83% of post-ChatGPT papers are open access (67% before), and 34% have authors from more than one country (20% before).

## Data source

- **API:** [OpenAlex](https://openalex.org), a free and open database of scholarly works
- **Endpoint:** `https://api.openalex.org/works`
- **Topic definition:** an education word in the title (`education`, `student(s)`, `teaching`, `classroom`, `tutoring`, `learners`) **and** an AI term in the title or abstract (`"artificial intelligence"`, `"machine learning"`, `ChatGPT`, `"intelligent tutoring"`, `"generative AI"`), articles only, 2015–2025
- **Two kinds of requests:**
  - `group_by=publication_year` gives the **true total** number of matching papers per year (1 request)
  - `sort=cited_by_count:desc` with cursor pagination gives the **300 most-cited papers per year** with their authors and institutions (22 requests)
- **Authentication:** OpenAlex requires a free API key. It is read from an environment variable (`OPENALEX_API_KEY`, from a `.env` file or Colab Secrets) and is never stored in the code.

## Architecture

```
OpenAlex API  ──►  pandas  ──►  SQLite  ──►  Dash
 (requests)       (cleaning)   (openalex.db)  (app.py)
```

1. **Ingestion – `fetch_openalex.py` (Part 1):** sends requests with `requests`, checks status codes, retries with a growing wait on errors 429/500+, and flattens the nested JSON (paper → authors → institutions) into four lists.
2. **Cleaning – `data_pipeline.py` (Part 2):** loads the lists into DataFrames, removes duplicates, handles missing values (each choice is explained in comments), filters out irrelevant records, standardizes text and data types, and adds new columns with vectorized NumPy and `groupby` (pre/post-ChatGPT era, citations per year, team size, international collaboration).
3. **Storage – `data_pipeline.py` (Part 3):** creates `openalex.db` with an explicit schema of 5 related tables and loads the cleaned data with `.to_sql()`.
4. **Dashboard – `app.py` (Parts 4–6):** queries the database with SQL (`SELECT`, `WHERE`, `GROUP BY`, `JOIN`) and shows 3 interactive Plotly charts controlled by 3 inputs.

### Database schema

| Table | Rows | Contents |
| --- | --- | --- |
| `works` | 3,042 | Papers: title, year, citations, open access, journal, era, team size |
| `authors` | 8,966 | Author IDs and names |
| `institutions` | 2,822 | Institution names, countries and types |
| `authorships` | 11,665 | Link table: which author, at which institution, wrote which paper |
| `yearly_counts` | 11 | True total papers per year and year-over-year growth |

The `works` table is a sample of the most-cited papers (up to 300 per year), so trends over time use `yearly_counts`, which counts every matching paper.

## Dashboard

- **Controls:** a year RangeSlider, a country Dropdown (empty = all countries) and an open-access Checklist
- **Charts:**
  - Papers per year (all matching papers), colored by era, with ChatGPT's release marked
  - A world map of where the research comes from
  - A bubble chart of the top 20 institutions: number of papers vs. average citations, bubble size = number of authors, color = country
- **Callbacks:** one callback updates the trend chart from the year range; a second takes all three controls and updates the map, the bubble chart and the summary line together. Empty selections show a "No data" message instead of an error.

![World map](dashboard2.png)

![Top institutions](dashboard3.png)

## Repository structure

| File | Purpose |
| --- | --- |
| `fetch_openalex.py` | Part 1: API requests and JSON parsing |
| `data_pipeline.py` | Parts 2–3: cleaning and SQLite database; also holds the SQL queries used by the app |
| `app.py` | Parts 4–6: Dash dashboard |
| `openalex.db` | The cleaned SQLite database |
| `OpenAlex_Final_Project1.ipynb` | Colab notebook that runs the whole project step by step, with outputs |
| `requirements.txt` | Python packages |
| `.gitignore` | Keeps the API key and the raw API download out of the repository |
| `dashboard*.png` | Dashboard screenshots |

## How to run it locally

1. **Download the project**
   ```bash
   git clone https://github.com/xoxovoxo/ai-education-research.git
   cd ai-education-research
   ```
2. **Install the packages** (Python 3.10 or newer)
   ```bash
   pip install -r requirements.txt
   ```
3. **Start the dashboard.** It uses the `openalex.db` already in the repository, so no API key is needed.
   ```bash
   python app.py
   ```
4. **Open the dashboard in your browser.** While `python app.py` is still running, go to `http://127.0.0.1:8050`. This is a local address: it only works on the same computer, and only while `app.py` is running. Stop the dashboard with Ctrl + C.

### Optional: download fresh data

1. Get a free API key at https://openalex.org/settings/api
2. Create a file named `.env` in the project folder containing:
   ```
   OPENALEX_API_KEY=your_key_here
   ```
3. Run:
   ```bash
   python data_pipeline.py --refresh
   ```
   This downloads the data again and rebuilds `openalex.db`. Numbers may differ slightly from the screenshots because citation counts change over time.

### Running in Google Colab

Open `OpenAlex_Final_Project1.ipynb` in Colab. Add the API key under 🔑 **Secrets** as `OPENALEX_API_KEY`, then run the cells in order. Step 10 runs the live dashboard inside the notebook.

## Limitations

- The topic is defined by keywords, so some relevant papers are missed and a few off-topic ones may be included.
- Country and institution charts use the most-cited sample, not every paper, so they show where *influential* research comes from.
- Recent papers have had less time to be cited, which lowers citation numbers for 2024–2025.
