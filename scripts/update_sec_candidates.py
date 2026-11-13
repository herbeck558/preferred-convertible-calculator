#!/usr/bin/env python3
"""Refresh recent SEC 8-K candidates for manual review; never edits curated profiles."""

import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parents[1]
CANDIDATES_PATH = ROOT / "data" / "sec_candidates.json"
SEARCH_URL = "https://efts.sec.gov/LATEST/search-index"
ARCHIVES_URL = "https://www.sec.gov/Archives/edgar/data"
SUBMISSIONS_URL = "https://data.sec.gov/submissions"
FORMS = {"424B2", "424B3", "424B5"}


class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden_depth += 1
        elif not self.hidden_depth and tag in {
            "br", "div", "h1", "h2", "h3", "li", "p", "table", "td", "th", "tr"
        }:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self.hidden_depth:
            self.hidden_depth -= 1
        elif not self.hidden_depth and tag in {
            "br", "div", "h1", "h2", "h3", "li", "p", "table", "td", "th", "tr"
        }:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden_depth:
            self.parts.append(data)


def extract_text(document):
    parser = TextExtractor()
    parser.feed(document)
    parser.close()
    return re.sub(r"\s+", " ", " ".join(parser.parts)).strip()


def normalize_accession(value):
    return str(value or "").replace("-", "").strip()


class SECClient:
    def __init__(self, email):
        self.headers = {
            "User-Agent": f"Preferred Convertible Modeler {email}",
            "Accept-Encoding": "gzip, deflate",
        }
        self.last_request_at = 0.0

    def get(self, url, params=None):
        for attempt in range(5):
            wait = 0.15 - (time.monotonic() - self.last_request_at)
            if wait > 0:
                time.sleep(wait)
            self.last_request_at = time.monotonic()
            try:
                response = requests.get(
                    url, params=params, headers=self.headers, timeout=30
                )
            except (requests.Timeout, requests.ConnectionError):
                if attempt == 4:
                    raise
                delay = min(2 ** attempt, 30)
            else:
                if response.status_code not in {429, 500, 502, 503, 504}:
                    response.raise_for_status()
                    return response
                if attempt == 4:
                    response.raise_for_status()
                try:
                    delay = min(max(float(response.headers.get("Retry-After", "")), 0), 60)
                except ValueError:
                    delay = min(2 ** attempt, 30)
            print(f"SEC retry {attempt + 1}/5 in {delay}s: {url}", file=sys.stderr)
            time.sleep(delay)
        raise RuntimeError(f"SEC request attempts exhausted: {url}")


def search_8k_filings(client, start_date, end_date):
    unique_hits = {}
    offset = 0
    expected_total = None
    while expected_total is None or offset < expected_total:
        response = client.get(
            SEARCH_URL,
            {
                "q": '"Certificate of Designations"',
                "dateRange": "custom",
                "startdt": start_date.isoformat(),
                "enddt": end_date.isoformat(),
                "forms": "8-K",
                "from": offset,
            },
        )
        hit_block = response.json().get("hits", {})
        raw_total = hit_block.get("total", 0)
        expected_total = (
            raw_total.get("value", 0) if isinstance(raw_total, dict) else raw_total
        )
        page = hit_block.get("hits", [])
        if not page:
            break
        for hit in page:
            source = hit.get("_source", {})
            hit_id = str(hit.get("_id", ""))
            accession = normalize_accession(
                source.get("adsh") or hit_id.partition(":")[0]
            )
            cik_list = source.get("ciks") or []
            if not isinstance(cik_list, list):
                cik_list = [cik_list]
            cik = str(source.get("cik") or (cik_list[0] if cik_list else "") or "")
            cik = cik.lstrip("0")
            if accession and cik and source.get("form", "8-K") == "8-K":
                display_names = source.get("display_names") or []
                if not isinstance(display_names, list):
                    display_names = [display_names]
                unique_hits[(cik, accession)] = {
                    "cik": cik,
                    "accession": accession,
                    "company": ", ".join(str(name) for name in display_names),
                    "filed": source.get("file_date", ""),
                    "hit_document": hit_id.partition(":")[2],
                }
        offset += len(page)
        print(f"Scanned {min(offset, expected_total)} of {expected_total} 8-K search hits.")
    return list(unique_hits.values())


def recent_submissions(client, cik):
    url = f"{SUBMISSIONS_URL}/CIK{cik.zfill(10)}.json"
    return client.get(url).json().get("filings", {}).get("recent", {})


def get_submission_document(submissions, accession):
    for index, value in enumerate(submissions.get("accessionNumber", [])):
        if normalize_accession(value) == accession:
            documents = submissions.get("primaryDocument", [])
            return documents[index] if index < len(documents) else ""
    return ""


def read_8k_and_exhibits(client, hit, document):
    accession_path = f"{hit['cik']}/{hit['accession']}"
    base_url = f"{ARCHIVES_URL}/{accession_path}"
    index = client.get(f"{base_url}/index.json").json()
    item_names = [
        item.get("name", "")
        for item in index.get("directory", {}).get("item", [])
        if item.get("name", "").lower().endswith((".htm", ".html", ".txt"))
    ]
    selected = [document] if document else []
    selected.extend(
        name for name in item_names
        if name != document
        and re.search(r"(?:ex|exhibit)[-_. ]?\d|d\d*ex[-_. ]?\d", name, re.I)
    )
    parts = []
    for name in selected[:20]:
        if name not in item_names and name != document:
            continue
        response = client.get(f"{base_url}/{name}")
        parts.append(extract_text(response.text))
    return "\n".join(parts)


def is_convertible_preferred_announcement(text):
    return bool(
        re.search(r"\bcertificate\s+of\s+designations\b", text, re.I)
        and re.search(r"\bpreferred\s+stock\b", text, re.I)
        and re.search(r"\bmandatory\s+(?:convertible|conversion)\b", text, re.I)
    )


def related_prospectuses(cik, filed, submissions):
    try:
        announcement_date = date.fromisoformat(filed)
    except ValueError:
        return []
    related = []
    for index, form in enumerate(submissions.get("form", [])):
        if form not in FORMS:
            continue
        try:
            filed_date = date.fromisoformat(submissions["filingDate"][index])
            accession = normalize_accession(submissions["accessionNumber"][index])
            document = submissions["primaryDocument"][index]
        except (IndexError, KeyError, TypeError, ValueError):
            continue
        if abs((filed_date - announcement_date).days) > 10:
            continue
        related.append({
            "form": form,
            "filed": filed_date.isoformat(),
            "accession": accession,
            "url": f"{ARCHIVES_URL}/{cik}/{accession}/{document}",
        })
    return related


def main():
    email = os.environ.get("SEC_CONTACT_EMAIL", "").strip()
    if not email or "@" not in email:
        raise SystemExit("Set the SEC_CONTACT_EMAIL environment variable to a contact email.")

    today = date.today()
    start_date = today - timedelta(days=30)
    client = SECClient(email)
    hits = search_8k_filings(client, start_date, today)
    previous = json.loads(CANDIDATES_PATH.read_text(encoding="utf-8"))
    existing = {
        candidate["accession"]: candidate
        for candidate in previous.get("candidates", [])
    }
    candidates = []
    submissions_by_cik = {}
    failed_accessions = []

    for index, hit in enumerate(hits, start=1):
        print(f"Reviewing announcement {index}/{len(hits)}: {hit['company']} {hit['filed']}")
        try:
            if hit["cik"] not in submissions_by_cik:
                submissions_by_cik[hit["cik"]] = recent_submissions(client, hit["cik"])
            document = get_submission_document(
                submissions_by_cik[hit["cik"]], hit["accession"]
            ) or hit["hit_document"]
            if not document:
                print(f"Missing primary document for accession {hit['accession']}.", file=sys.stderr)
                continue
            text = read_8k_and_exhibits(client, hit, document)
            if not is_convertible_preferred_announcement(text):
                continue
            candidate = {
                "company": hit["company"],
                "cik": hit["cik"],
                "filed": hit["filed"],
                "accession": hit["accession"],
                "form": "8-K",
                "url": f"{ARCHIVES_URL}/{hit['cik']}/{hit['accession']}/{document}",
                "related_prospectuses": related_prospectuses(
                    hit["cik"],
                    hit["filed"],
                    submissions_by_cik[hit["cik"]],
                ),
                "review_status": "pending",
                "review_notes": "",
            }
            prior = existing.get(hit["accession"], {})
            candidate["review_status"] = prior.get("review_status", "pending")
            candidate["review_notes"] = prior.get("review_notes", "")
            candidates.append(candidate)
        except requests.RequestException as error:
            failed_accessions.append(hit["accession"])
            print(
                f"Could not inspect accession {hit['accession']}: {error}",
                file=sys.stderr,
            )

    current_accessions = {candidate["accession"] for candidate in candidates}
    for candidate in previous.get("candidates", []):
        if (
            candidate.get("review_status", "pending") == "pending"
            and candidate.get("accession") not in current_accessions
        ):
            candidates.append(candidate)

    candidates.sort(
        key=lambda candidate: (
            candidate.get("filed", ""),
            candidate["accession"],
        ),
        reverse=True,
    )
    output = {
        "schema_version": 1,
        "last_checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "window_start": start_date.isoformat(),
        "window_end": today.isoformat(),
        "failed_accessions": failed_accessions,
        "candidates": candidates,
    }
    CANDIDATES_PATH.write_text(
        json.dumps(output, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {len(candidates)} pending/reviewed candidates to {CANDIDATES_PATH}.")


if __name__ == "__main__":
    main()
