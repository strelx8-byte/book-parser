import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin
import json
import argparse
import time
from typing import TypedDict
import logging

BASE_URL = "https://books.toscrape.com/"
PAGE_URL_TEMPLATE = "https://books.toscrape.com/catalogue/page-%d.html"
BOOKS_PER_PAGE = 20
DEFAULT_TIMEOUT = 15
DEFAULT_RETRIES = 3
RATING_MAP = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
CURRENCY_MAP = {"$": "USD", "€": "EUR", "¥": "JPY", "£": "GBP"}
AVAILABILITY_MAP = {"instock": True, "outofstock": False}


metadata = {
    "requested": 0,
    "scraped": 0,
    "skipped": 0,
    "incomplete": 0,
    "pages": 0,
    "books_per_page": BOOKS_PER_PAGE,
}


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("app.log"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)


class Book(TypedDict):
    url: str
    rating: int | None
    title: str
    price_amount: float | None
    price_currency: str | None
    availability: bool | None


def parse_books(html: str, seen: set[str]) -> list[Book]:
    soup = BeautifulSoup(html, "html.parser")

    parsed_books = []
    books = soup.find_all(class_="product_pod")

    for book_index, book in enumerate(books, 1):
        heading = book.select_one("h3 > a")
        if not heading:
            logger.warning(
                "Book No. %d was not processed",
                book_index,
                extra={"reason": "Heading was not found"},
            )
            metadata["skipped"] += 1
            continue

        relative_url = heading.get("href")
        if not relative_url:
            logger.warning(
                "Book No. %d was not processed",
                book_index,
                extra={"reason": "Relative_url was not found"},
            )
            metadata["skipped"] += 1
            continue

        url = urljoin(BASE_URL, relative_url)

        if url in seen:
            logger.warning(
                "Book No. %d was not processed",
                book_index,
                extra={"reason": "Duplicate (already present in the data)"},
            )
            metadata["skipped"] += 1
            continue

        seen.add(url)

        title = heading.get("title")
        if not title:
            logger.warning(
                "Book No. %d was not processed",
                book_index,
                extra={"reason": "Title was not found"},
            )
            metadata["skipped"] += 1
            continue

        title = title.strip()

        rating = price_amount = price_currency = availability = None

        rating_element = book.find(class_="star-rating")
        if rating_element:
            rating = RATING_MAP.get(
                next(
                    (
                        x.lower().strip()
                        for x in (rating_element.get("class") or [])
                        if x != "star-rating"
                    ),
                    "",
                ),
                None,
            )

        price_element = book.find(class_="price_color")
        if price_element:
            text = price_element.get_text(strip=True)
            digits = "".join(c for c in text if c.isdigit() or c == ".")
            price_amount = float(digits) if digits else None
            price_currency = CURRENCY_MAP.get(
                next((c for c in text if c in CURRENCY_MAP), ""),
                None,
            )

        availability_element = book.find(class_="availability")
        if availability_element:
            availability = AVAILABILITY_MAP.get(
                next(
                    (
                        x.lower().strip()
                        for x in (availability_element.get("class") or [])
                        if x != "availability"
                    ),
                    "",
                ),
                None,
            )

        result: Book = {
            "url": url,
            "rating": rating,
            "title": title,
            "price_amount": price_amount,
            "price_currency": price_currency,
            "availability": availability,
        }

        parsed_books.append(result)

        logger.info("Book No. %d has been processed", book_index)

        if (
            rating is None
            or price_amount is None
            or price_currency is None
            or availability is None
        ):
            metadata["incomplete"] += 1
        else:
            metadata["scraped"] += 1

    return parsed_books


def scrape_page(index: int, delay: int) -> tuple[str | None, int | None]:
    inner_html = None
    status = None

    for attempt in range(1, DEFAULT_RETRIES + 1):
        try:
            response = requests.get(
                PAGE_URL_TEMPLATE % index,
                timeout=DEFAULT_TIMEOUT,
            )
            metadata["requested"] += 1
            response.raise_for_status()

            inner_html = response.text

            logger.info("[%d/%d] The page was scraped", attempt, DEFAULT_RETRIES)
            metadata["pages"] += 1

            break

        except (
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
        ):
            logger.error(
                "[%d/%d] Request not fulfilled",
                attempt,
                DEFAULT_RETRIES,
                exc_info=True,
            )
            if attempt < DEFAULT_RETRIES:
                time.sleep(delay)

        except requests.exceptions.HTTPError as exc:
            logger.error("[%d/%d]", attempt, DEFAULT_RETRIES, exc_info=True)
            status = exc.response.status_code if exc.response is not None else None

            if status in (500, 502, 503, 504) and attempt < DEFAULT_RETRIES:
                time.sleep(delay)
                continue

            break

    return inner_html, status


def pipeline(quantity: int, delay: int, gentle: bool) -> None:

    if quantity == 0:
        logger.warning("Quantity is zero. Nothing to scrape.")
        return

    metadata["requested"] = metadata["scraped"] = metadata["skipped"] = metadata[
        "incomplete"
    ] = metadata["pages"] = 0

    metadata["books_per_page"] = BOOKS_PER_PAGE

    output = []
    seen = set()

    pages = (quantity + BOOKS_PER_PAGE - 1) // BOOKS_PER_PAGE
    pages_indices = range(1, pages + 1)

    start_time = time.perf_counter()

    for page_index in pages_indices:
        inner_html, status = scrape_page(page_index, delay)

        if status == 404:
            break

        if not inner_html:
            continue

        parsed_books = parse_books(inner_html, seen)

        output.extend(parsed_books)

        logger.info(
            "Already parsed: %d/%d",
            metadata["incomplete"] + metadata["scraped"],
            quantity,
        )

        if gentle:
            logger.info("Delay between requests: %d seconds", delay)
            time.sleep(delay)

    elapsed = time.perf_counter() - start_time
    logger.info("Execution time: %.2f seconds", elapsed)

    output.sort(key=lambda x: x["title"].lower())

    output = output[:quantity]

    metadata["scraped"] = sum(
        1
        for book in output
        if all(
            book[key] is not None
            for key in ("rating", "price_amount", "price_currency", "availability")
        )
    )

    metadata["incomplete"] = len(output) - metadata["scraped"]

    output = {"meta": metadata, "books": output}

    if not metadata["incomplete"] and not metadata["scraped"]:
        logger.error("The program failed to parse anything")
        return

    elif metadata["incomplete"] + metadata["scraped"] < quantity:
        logger.warning("The program cannot parse any more")

    logger.info(
        "Was parsed: %d/%d",
        metadata["incomplete"] + metadata["scraped"],
        quantity,
    )

    with open("output.json", "w", encoding="utf-8") as file:
        json.dump(output, file, ensure_ascii=False, indent=4)

    logger.info("Saved to output.json")


if __name__ == "__main__":

    def non_negative_int(value):
        try:
            ivalue = int(value)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{value} is not an integer")

        if ivalue < 0:
            raise argparse.ArgumentTypeError(
                f"{value} cannot be negative (must be >= 0)"
            )
        return ivalue

    parser = argparse.ArgumentParser(description="Scrapes the site books.toscrape.com")

    parser.add_argument(
        "quantity",
        type=non_negative_int,
        help="The number of books to scrape",
    )

    parser.add_argument(
        "--delay",
        type=non_negative_int,
        default=5,
        help="Delay between page scraping and timeouts",
    )

    parser.add_argument(
        "-g",
        action="store_true",
        default=False,
        help="Gentle scraping: adding delays between requests to pages "
        "(the delay can be configured using the --delay argument)",
    )

    args = parser.parse_args()

    pipeline(args.quantity, args.delay, args.g)
