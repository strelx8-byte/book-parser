# Book Parser

A scraper for [books.toscrape.com](https://books.toscrape.com/).

## Versions

* **v0** — a draft built to verify that scraping is possible. It scrapes only the first book it finds on the page. Its output is pretty-printed JSON printed to the terminal; it does not write any file. Stays in the repo as-is.
* **v1** — the previous working version. Takes the number of books to scrape as a CLI argument, calculates how many catalogue pages are needed, scrapes them synchronously, and saves the result to `output.json`. It prints progress to the terminal.
* **v2** — the current main version. A refactor of v1: configuration constants (URLs, books per page, timeout, retry count, etc.) are extracted to the top of the file, `print` is replaced with the `logging` module, and scraped data is normalized before saving. Behaviour and CLI stay compatible with v1. **Additionally, v2 introduces URL deduplication, case-insensitive sorting of book titles, and collection of run metadata (requested, scraped, skipped, incomplete, pages, books_per_page). In v2 the output file has a new shape: `{"meta": {...}, "books": [...]}`.**

## How v2 works

1. `v2.py` is run from the terminal with a single required argument — the number of books to scrape.
2. That number is divided by `BOOKS_PER_PAGE` (defined as a constant at the top of the file) and rounded up to determine how many catalogue pages need to be requested.
3. For each page the pipeline runs `scrape_page` → `parse_books` (synchronously, page by page). Each page request uses the `DEFAULT_TIMEOUT` constant and is retried up to `DEFAULT_RETRIES` times on timeout or connection error.
4. Parsed records go through a normalization step: `rating` becomes an integer (1–5), `price` is split into `price_amount` (float) and `price_currency` (e.g. `"GBP"`), `availability` becomes a boolean. `url` and `title` remain required and non-null; the other fields may be `null` if the corresponding element was not found on the page.
5. **A record is skipped during processing if it is a duplicate — i.e. its URL is already present in the data collected so far. This applies both to repeated URLs within the same catalogue page and to URLs seen on earlier pages.** **Run metadata is collected along the way**:
   * `requested` — the number of catalogue pages that were requested,
   * `scraped` — how many books were actually parsed,
   * `skipped` — how many records were dropped during parsing or deduplication,
   * `incomplete` — how many records have at least one `null` field,
   * `pages` — the number of catalogue pages that were successfully fetched,
   * `books_per_page` — the value of `BOOKS_PER_PAGE`.
6. **Before the file is written, the collected books are sorted case-insensitively by `title`.** Then everything is written to `output.json` in the project root in the new shape:

   ```json
   {"meta": {...}, "books": [{...}, ...]}
   ```

   If fewer books were parsed than requested, the script reports the actual count and still writes the file. Progress and errors are emitted via `logging`, both to the console in real time and to `app.log` in real time. **The metadata is stored only in `output.json`; it is not printed to the console.**

### v1 (for reference)

1. `v1.py` is run from the terminal with a single required argument — the number of books to scrape.
2. That number is divided by `BOOKS_PER_PAGE` and rounded up to determine how many catalogue pages need to be fetched.
3. For each page the pipeline runs `scrape_page` → `parse_books` (synchronously, page by page). Each page request has a 15-second timeout and is retried up to 3 times on timeout or connection error.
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

Arguments:

* `<number_of_books>` — how many books to scrape (required, integer).
* `--delay SECONDS` — delay in seconds used between retries and (with `-g`) between page requests. Default: `5`.
* `-g` — "gentle" mode: sleep `--delay` seconds after each successfully scraped page to avoid hitting the server too hard.

Examples:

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

`output.json` is an object with two top-level keys:

* `meta` — run metadata: `requested`, `scraped`, `skipped`, `incomplete`, `pages`, `books_per_page` (see “How v2 works” step 5 for the meaning of each field).
* `books` — a JSON array of book objects. Records are deduplicated **during processing** (a record is skipped if its URL is already present in the data collected so far) and sorted **case-insensitively by `title` right before the file is written**.

`url` and `title` are always present and non-null (books without them are skipped during parsing). `rating`, `price_amount`, `price_currency` and `availability` may be `null` if the corresponding element was not found on the page. In v2 these fields are passed through a normalization step, so their types are consistent across records.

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

> Note: `output.json` shape differs between v1 (plain array) and v2 (object with `meta` + `books`). If you have downstream consumers of the v1 file, they need to be updated to read `data["books"]`.

## Limitations

* The script is synchronous: pages are fetched one after another, so a large `number_of_books` value means a proportionally longer runtime.
* books.toscrape.com contains 1000 books in total. Requesting more than that will return fewer entries than asked; the script reports the actual count.
* **URL deduplication skips a record (rather than raising an error) if its URL is already present in the data collected so far — whether the duplicate appeared earlier on the same catalogue page or on a previous page. As a result, the final number of books in `output.json` may be lower than requested.**
* Each page request is retried up to `DEFAULT_RETRIES` times (v2) / 3 times (v1) on timeout or connection error. If a page fails with a 404 error, the script stops, assuming there are no further pages, and saves whatever has already been collected. As a result, `output.json` may contain fewer books than requested even though the script completes successfully.
* Logs are written both to the console in real time and to `app.log` in real time.

## License

MIT
