# Book Parser

A scraper for [books.toscrape.com](https://books.toscrape.com/).

## Versions

* **v0** — a draft built to verify that scraping is possible. It scrapes only the first book it finds on the page. Its output is pretty-printed JSON printed to the terminal; it does not write any file. Stays in the repo as-is.
* **v1** — the previous working version. Takes the number of books to scrape as a CLI argument, calculates how many catalogue pages are needed, scrapes them synchronously, and saves the result to `output.json`. It prints progress to the terminal.
* **v2 (final)** — the current and **final** main version. A refactor of v1 with the following final characteristics:
  * Configuration constants (URLs, books per page, timeout, retry count, etc.) extracted to the top of the file.
  * `print` replaced with the `logging` module (console + `app.log` in real time).
  * Scraped data normalized before saving (`rating` → int, price split into amount + currency, `availability` → bool).
  * URL deduplication across all pages.
  * Case‑insensitive sorting of book titles before writing the file.
  * Run metadata collected (`requested`, `scraped`, `skipped`, `incomplete`, `pages`, `books_per_page`) and saved alongside the books.
  * Safer comparisons, simplified HTTP status checks, redundant comment removed, and correct handling of a zero‑book request.
  * Counters recalculated after truncation so they reflect the final output.
  * Output file has a new shape: `{"meta": {...}, "books": [...]}`.
  * **Execution time is measured and printed to the console** (as `Execution time: %.2f seconds`) right before the data is saved to `output.json`.

## How v2 works

1. `v2.py` is run from the terminal with a single required argument — the number of books to scrape.
2. That number is divided by `BOOKS_PER_PAGE` (defined as a constant at the top of the file) and rounded up to determine how many catalogue pages need to be requested.
3. For each page the pipeline runs `scrape_page` → `parse_books` (synchronously, page by page). Each page request uses the `DEFAULT_TIMEOUT` constant and is retried up to `DEFAULT_RETRIES` times on timeout or connection error.
4. Parsed records go through a normalization step: `rating` becomes an integer (1–5), `price` is split into `price_amount` (float) and `price_currency` (e.g. `"GBP"`), `availability` becomes a boolean. `url` and `title` remain required and non‑null; the other fields may be `null` if the corresponding element was not found on the page.
5. **A record is skipped during processing if it is a duplicate — i.e. its URL is already present in the `seen` set.** This set is maintained across all pages, so duplicates are caught whether they appear on the same page or on an earlier one.
6. **Run metadata is collected along the way**:
   * **`requested`** — the total number of **HTTP attempts** made (including retries on timeout or connection errors).
   * **`scraped`** — the number of **fully populated** records successfully parsed (records with no `null` fields). This is recalculated after truncation.
   * **`skipped`** — how many records were dropped during parsing (e.g. missing required `url` or `title`) or deduplication.
   * **`incomplete`** — how many records have **at least one `null` field** (i.e. partially filled). This is recalculated after truncation.
   * **`pages`** — the number of catalogue pages that were successfully fetched.
   * **`books_per_page`** — the value of `BOOKS_PER_PAGE`.
7. **Before the file is written, the collected books are sorted case‑insensitively by `title`.** Then everything is written to `output.json` in the project root in the new shape: `{"meta": {...}, "books": [{...}, ...]}`.
8. If fewer books were parsed than requested, the script reports the actual count and still writes the file.
9. **Execution time is printed to the console just before saving** in the format `Execution time: X.XX seconds`.
10. Progress, errors and the execution‑time message are emitted via `logging`, both to the console in real time and to `app.log` in real time.

**Execution time is printed to the console; the `meta` object in `output.json` does not include execution time.**

### v1 (for reference)

1. `v1.py` is run from the terminal with a single required argument — the number of books to scrape.
2. That number is divided by `BOOKS_PER_PAGE` and rounded up to determine how many catalogue pages need to be fetched.
3. For each page the pipeline runs `scrape_page` → `parse_books` (synchronously, page by page). Each page request has a 15‑second timeout and is retried up to 3 times on timeout or connection error.
4. At the end all parsed books are written to `output.json` in the project root as a plain JSON array. If fewer books were parsed than requested, the script reports the actual count and still writes the file.

## Installation

Run the following commands **from the project root directory**.

```bash
# 1. Create a virtual environment
python -m venv venv

# 2. Activate it
# Linux / macOS:
source venv/bin/activate
# Windows (cmd/PowerShell):
venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt
```

## Usage

```bash
python v2.py <number_of_books> [--delay SECONDS] [-g]
```

**Arguments:**

* `<number_of_books>` — how many books to scrape (required, integer). Zero is handled correctly.
* `--delay SECONDS` — delay in seconds used between retries and (with `-g`) between page requests. Default: `5`.
* `-g` — "gentle" mode: sleep `--delay` seconds after each successfully scraped page to avoid hitting the server too hard.

**Examples:**

```bash
# Scrape 40 books with default settings
python v2.py 40

# Scrape 100 books, 2-second delay, gentle mode
python v2.py 100 --delay 2 -g

# Show help
python v2.py --help
```

The result is written to `output.json` in the project root.

v1 is still runnable the same way as before:

```bash
python v1.py <number_of_books> [--delay SECONDS] [-g]
```

`v0.py` is kept for reference — it just grabs the first book on the page and prints it to the terminal as indented JSON:

```bash
python v0.py
```

## Output format

`output.json` is an object with two top‑level keys:

* `meta` — run metadata: `requested`, `scraped`, `skipped`, `incomplete`, `pages`, `books_per_page` (see “How v2 works” step 6 for the meaning of each field).
* `books` — a JSON array of book objects.

Records are deduplicated **during processing** (a record is skipped if its URL is already present in the `seen` set) and sorted **case‑insensitively by `title` right before the file is written**.

`url` and `title` are always present and non‑null (books without them are skipped during parsing). `rating`, `price_amount`, `price_currency` and `availability` may be `null` if the corresponding element was not found on the page. In v2 these fields are passed through a normalization step, so their types are consistent across records.

**Note on counters:** Because `scraped` counts only fully populated records, a record with any missing field (even a single `null`) will be counted in `incomplete` and **not** in `scraped`. The counters are designed to reflect the final output, not the raw parsing pipeline.

```json
{
  "meta": {
    "requested": 1,
    "scraped": 20,
    "skipped": 0,
    "incomplete": 0,
    "pages": 1,
    "books_per_page": 20
  },
  "books": [
    {
      "url": "https://books.toscrape.com/a-light-in-the-attic_1000/index.html",
      "rating": 3,
      "title": "A Light in the Attic",
      "price_amount": 51.77,
      "price_currency": "GBP",
      "availability": true
    }
  ]
}
```

> **Note:** `output.json` shape differs between v1 (plain array) and v2 (object with `meta` + `books`). If you have downstream consumers of the v1 file, they need to be updated to read `data["books"]`.

## Limitations

* The script is synchronous: pages are fetched one after another, so a large `number_of_books` may take a while.
* Each page request is retried up to `DEFAULT_RETRIES` times (v2) / 3 times (v1) on timeout or connection error. If a page fails with a 404 error, the script stops, assuming there are no further pages, and saves whatever has already been collected. As a result, `output.json` may contain fewer books than requested even though the script completes successfully.
* Logs are written both to the console in real time and to `app.log` in real time.

## License

MIT
