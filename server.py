#!/usr/bin/env python3
"""
ERIC MCP Server for Claude Desktop
====================================
A Model Context Protocol server for searching the ERIC (Education Resources
Information Center) database via its public API.

ERIC is the world's largest education research database, containing 2M+
records dating back to 1966. It includes journal articles, reports, conference
papers, dissertations, and grey literature. Approximately 40% of ERIC's
collection is grey literature (reports, white papers, studies) not found in
other databases.

API: https://api.ies.ed.gov/eric/
No API key required. Free and open.

Usage — add to claude_desktop_config.json:
{
    "mcpServers": {
        "eric": {
            "command": "/path/to/eric-mcp-server/venv/bin/python3",
            "args": ["/path/to/eric-mcp-server/server.py"]
        }
    }
}
"""

import html
import logging
import re
from typing import Optional

import httpx
try:
    # mcp 2.x renamed FastMCP to MCPServer
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:
    # mcp 1.x
    from mcp.server.fastmcp import FastMCP

# ── Configuration ──────────────────────────────────────────────────────────

API_BASE = "https://api.ies.ed.gov/eric/"

ALL_FIELDS = [
    "id", "title", "author", "source", "publicationdateyear", "description",
    "subject", "peerreviewed", "abstractor", "audience", "authorxlink",
    "e_datemodified", "e_fulltextauth", "e_yearadded", "educationlevel",
    "identifiersgeo", "identifierslaw", "identifierstest", "iescited",
    "iesfunded", "iesgrantcontractnum", "iesgrantcontractnumxlink",
    "ieslinkpublication", "ieslinkwwcreviewguide", "ieswwcreviewed",
    "institution", "isbn", "issn", "language", "publicationtype",
    "publisher", "sourceid", "sponsor", "url",
]

# Standard fields returned by default for search results
DEFAULT_FIELDS = [
    "id", "title", "author", "source", "publicationdateyear", "description",
    "subject", "peerreviewed", "publicationtype", "educationlevel",
    "e_fulltextauth", "issn", "isbn", "url", "language", "institution",
    "sponsor", "identifiersgeo", "sourceid",
]

# The API returns at most this many records per request
MAX_ROWS = 200

# The first year ERIC covers
FIRST_YEAR = 1966

ERIC_ID_PATTERN = re.compile(r"^E[DJ]\d+$", re.IGNORECASE)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("eric-mcp")

# This server's version, as it reports it to a client. Raise it when the server changes,
# here, in the copy of this file under src/ and in pyproject.toml.
SERVER_VERSION = "1.0.0"


def _create_server() -> FastMCP:
    """The server, reporting its own version.

    Left alone, mcp 2.x reports an empty version and mcp 1.x reports the SDK's.
    """
    try:
        return FastMCP("ERIC", version=SERVER_VERSION)
    except TypeError:
        # mcp 1.x takes no version
        server = FastMCP("ERIC")
        server._mcp_server.version = SERVER_VERSION
        return server


mcp = _create_server()

# Store last results for export
_last_results: list[dict] = []

# ── Helpers ────────────────────────────────────────────────────────────────


class EricAPIError(Exception):
    """The ERIC API rejected a request."""


async def _get(params: dict) -> dict:
    """Make a request to the ERIC API.

    ERIC reports a rejected query (bad syntax, unknown field) in the body of
    a reply whose HTTP status is 200, so the body is checked as well.
    """
    params.setdefault("format", "json")
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(API_BASE, params=params)
        resp.raise_for_status()
        data = resp.json()
    error = data.get("error") if isinstance(data, dict) else None
    if error:
        message = error.get("msg") if isinstance(error, dict) else str(error)
        raise EricAPIError(message or "ERIC rejected the request")
    return data


def _failure(e: Exception) -> str:
    """What to tell the user when a request failed."""
    if isinstance(e, EricAPIError):
        return f"ERIC rejected the query: {e}"
    if isinstance(e, httpx.HTTPStatusError):
        return f"ERIC API error: {e.response.status_code} — {e.response.text[:300]}"
    if isinstance(e, httpx.TimeoutException):
        return "ERIC did not answer within 30 seconds. Try again shortly."
    return f"Request failed: {e}"


def _items(value) -> list[str]:
    """A field as a list of clean strings.

    ERIC gives some fields as a list and some as a single value, and text
    carries HTML entities such as &apos;.
    """
    if value is None:
        return []
    values = value if isinstance(value, list) else [value]
    cleaned = []
    for v in values:
        text = html.unescape(str(v)).strip() if v is not None else ""
        if text:
            cleaned.append(text)
    return cleaned


def _text(value, sep: str = "; ") -> str:
    """A field as one string, "" when it is empty."""
    return sep.join(_items(value))


def _clean(value):
    """A field as one string, or None when it is empty."""
    return _text(value) or None


def _has_full_text(doc: dict) -> bool:
    """Whether ERIC holds the full text. The API gives 1 or 0."""
    return str(doc.get("e_fulltextauth", "")).strip() in ("1", "T")


def _pdf_url(doc: dict) -> Optional[str]:
    eric_id = _text(doc.get("id"))
    if _has_full_text(doc) and eric_id:
        return f"https://files.eric.ed.gov/fulltext/{eric_id}.pdf"
    return None


def _serial_numbers(value) -> list[str]:
    """ISSNs or ISBNs without the "ISSN-" or "ISBN-" label ERIC puts in front."""
    return [re.sub(r"^E?IS[SB]N[-: ]*", "", v, flags=re.IGNORECASE) for v in _items(value)]


def _doi(doc: dict) -> Optional[str]:
    """The DOI, when the record's URL is a doi.org link."""
    match = re.match(r"^https?://(?:dx\.)?doi\.org/(10\.\S+)$", _text(doc.get("url")), re.IGNORECASE)
    return match.group(1) if match else None


def _parse_sourceid(sourceid: str) -> dict:
    """Volume, issue and pages from a citation such as "v51 n4 p420-443 Dec 2019"."""
    parts: dict = {}
    if not sourceid or not re.match(r"^v\S+", sourceid):
        return parts
    volume = re.match(r"^v(\S+)", sourceid)
    issue = re.search(r"\sn(\S+)", sourceid)
    pages = re.search(r"\sp(\d\S*)", sourceid)
    article = re.search(r"\s(?:Article\s+(\S+)|(e\d+))(?=\s|$)", sourceid)
    if volume:
        parts["volume"] = volume.group(1)
    if issue:
        parts["issue"] = issue.group(1)
    if pages:
        start, _, end = pages.group(1).partition("-")
        parts["start_page"] = start
        if end:
            parts["end_page"] = end
    elif article:
        parts["start_page"] = article.group(1) or article.group(2)
    return parts


def _quote(text: str) -> str:
    """Text as a quoted phrase for an ERIC query."""
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _year(value, name: str) -> Optional[int]:
    """A year argument as a number; None when it was not given."""
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip()
    if not re.match(r"^\d{4}$", text):
        raise ValueError(f"{name} must be a four-digit year, e.g. 2020 (got {value!r})")
    return int(text)


def _year_filter(year_from, year_to) -> Optional[str]:
    """A publication-year range for an ERIC query, or None when no year was given."""
    first = _year(year_from, "year_from")
    last = _year(year_to, "year_to")
    if first is None and last is None:
        return None
    if first is not None and last is not None and first > last:
        raise ValueError(f"year_from ({first}) is later than year_to ({last})")
    if first is not None and first == last:
        return f"publicationdateyear:{first}"
    return f"publicationdateyear:[{first if first is not None else FIRST_YEAR} TO {last if last is not None else '*'}]"


def _build_search(
    query: str,
    search_type: str = "keyword",
    peer_reviewed: bool = False,
    full_text_only: bool = False,
    year_from=None,
    year_to=None,
    education_level: Optional[str] = None,
) -> str:
    """The ERIC query for a search and its filters."""
    query = query.strip()
    if not query:
        raise ValueError("query is empty")
    if search_type in ("title", "author", "subject", "source"):
        search = f"{search_type}:{_quote(query)}"
    else:
        search = query

    filters = []
    if peer_reviewed:
        filters.append("peerreviewed:T")
    if full_text_only:
        filters.append("e_fulltextauth:1")
    years = _year_filter(year_from, year_to)
    if years:
        filters.append(years)
    if education_level and education_level.strip():
        filters.append(f"educationlevel:{_quote(education_level.strip())}")

    if not filters:
        return search
    # Brackets keep an OR inside the query from swallowing the filters
    if search_type not in ("title", "author", "subject", "source"):
        search = f"({search})"
    return " AND ".join([search] + filters)


def _format_record(doc: dict, verbose: bool = False) -> str:
    """Format a single ERIC record for display."""
    lines = []
    eric_id = _text(doc.get("id")) or "Unknown"
    title = _text(doc.get("title")) or "No title"
    authors = _clean(doc.get("author"))
    source = _text(doc.get("source"))
    sourceid = _text(doc.get("sourceid"))
    year = _text(doc.get("publicationdateyear"))
    peer = _text(doc.get("peerreviewed"))
    pub_type = _clean(doc.get("publicationtype"))
    edu_level = _clean(doc.get("educationlevel"))
    descriptors = _clean(doc.get("subject"))
    abstract = _text(doc.get("description"))
    url = _text(doc.get("url"))
    issn = _text(_serial_numbers(doc.get("issn")), ", ")
    isbn = _text(_serial_numbers(doc.get("isbn")), ", ")
    institution = _clean(doc.get("institution"))
    sponsor = _clean(doc.get("sponsor"))
    languages = [l for l in _items(doc.get("language")) if l.lower() != "english"]
    geo = _clean(doc.get("identifiersgeo"))
    pdf = _pdf_url(doc)

    lines.append(f"**{title}**")
    if authors:
        lines.append(f"Authors: {authors}")
    if source:
        # sourceid already ends with the date ("v51 n4 p420-443 Dec 2019")
        if sourceid and sourceid.startswith("v"):
            lines.append(f"Source: {source}, {sourceid}")
        elif year:
            lines.append(f"Source: {source}, {year}")
        else:
            lines.append(f"Source: {source}")
    elif year:
        lines.append(f"Year: {year}")

    lines.append(f"ERIC Number: {eric_id}")

    tags = []
    if peer == "T":
        tags.append("Peer-Reviewed")
    if pdf:
        tags.append("Full Text on ERIC")
    if pub_type:
        tags.append(pub_type)
    if tags:
        lines.append(f"Type: {' | '.join(tags)}")

    if edu_level:
        lines.append(f"Education Level: {edu_level}")
    if languages:
        lines.append(f"Language: {', '.join(languages)}")
    if institution:
        lines.append(f"Institution: {institution}")
    if sponsor:
        lines.append(f"Sponsor: {sponsor}")
    if geo:
        lines.append(f"Location: {geo}")
    if issn:
        lines.append(f"ISSN: {issn}")
    if isbn:
        lines.append(f"ISBN: {isbn}")

    if url:
        lines.append(f"URL: {url}")
    lines.append(f"ERIC Link: https://eric.ed.gov/?id={eric_id}")
    if pdf:
        lines.append(f"Full Text: {pdf}")

    if verbose and abstract:
        lines.append(f"\nAbstract: {abstract}")
    if verbose and descriptors:
        lines.append(f"\nDescriptors: {descriptors}")

    return "\n".join(lines)


def _doc_type(doc: dict) -> tuple[str, str]:
    """The RIS type and BibTeX entry type for a record."""
    pub_type = _text(doc.get("publicationtype"))
    if "Journal Articles" in pub_type:
        return "JOUR", "article"
    if "Dissertations" in pub_type or "Theses" in pub_type:
        return "THES", "mastersthesis" if "Masters" in pub_type else "phdthesis"
    if "Books" in pub_type:
        return "BOOK", "book"
    if "Speeches" in pub_type or "Proceedings" in pub_type:
        return "CONF", "inproceedings"
    if "Reports" in pub_type:
        return "RPRT", "techreport"
    return "GEN", "misc"


def _to_ris(doc: dict) -> str:
    """Convert an ERIC record to RIS format."""
    eric_id = _text(doc.get("id"))
    ris_type, _ = _doc_type(doc)
    lines = [f"TY  - {ris_type}"]

    title = _text(doc.get("title"))
    if title:
        lines.append(f"TI  - {title}")
    for author in _items(doc.get("author")):
        lines.append(f"AU  - {author}")

    year = _text(doc.get("publicationdateyear"))
    if year:
        lines.append(f"PY  - {year}")
        lines.append(f"DA  - {year}///")

    source = _text(doc.get("source"))
    if source:
        if ris_type == "JOUR":
            lines.append(f"JO  - {source}")
            lines.append(f"T2  - {source}")
        else:
            lines.append(f"PB  - {source}")

    if ris_type == "JOUR":
        citation = _parse_sourceid(_text(doc.get("sourceid")))
        if citation.get("volume"):
            lines.append(f"VL  - {citation['volume']}")
        if citation.get("issue"):
            lines.append(f"IS  - {citation['issue']}")
        if citation.get("start_page"):
            lines.append(f"SP  - {citation['start_page']}")
        if citation.get("end_page"):
            lines.append(f"EP  - {citation['end_page']}")

    abstract = _text(doc.get("description"))
    if abstract:
        lines.append(f"AB  - {abstract}")
    for subject in _items(doc.get("subject")):
        lines.append(f"KW  - {subject}")
    for number in _serial_numbers(doc.get("issn")) + _serial_numbers(doc.get("isbn")):
        lines.append(f"SN  - {number}")
    for language in _items(doc.get("language")):
        lines.append(f"LA  - {language}")

    doi = _doi(doc)
    if doi:
        lines.append(f"DO  - {doi}")
    url = _text(doc.get("url"))
    if url:
        lines.append(f"UR  - {url}")
    lines.append(f"UR  - https://eric.ed.gov/?id={eric_id}")
    pdf = _pdf_url(doc)
    if pdf:
        lines.append(f"L1  - {pdf}")

    # ERIC number as accession number
    lines.append(f"AN  - {eric_id}")
    lines.append("DB  - ERIC")
    lines.append("ER  - ")
    return "\n".join(lines)


_BIBTEX_ESCAPES = {
    "\\": "\\textbackslash{}",
    "{": "\\{",
    "}": "\\}",
    "&": "\\&",
    "%": "\\%",
    "$": "\\$",
    "#": "\\#",
    "_": "\\_",
    "~": "\\textasciitilde{}",
    "^": "\\textasciicircum{}",
}


_LONE_BRACES = {"{": r"\textbraceleft{}", "}": r"\textbraceright{}"}


def _lone_braces(text: str) -> set:
    r"""The positions of the braces in a text that have no partner.

    BibTeX counts braces even after a backslash, so "\{" on its own would leave
    the field open and "\}" would close it early: either way the rest of the
    file is misread.
    """
    lone, opened = set(), []
    for i, c in enumerate(text):
        if c == "{":
            opened.append(i)
        elif c == "}":
            if opened:
                opened.pop()
            else:
                lone.add(i)
    lone.update(opened)
    return lone


def _bibtex_escape(text: str) -> str:
    r"""Text made safe for a BibTeX field.

    Paired braces become \{ and \}; a brace with no partner becomes a command.
    """
    lone = _lone_braces(text)
    return "".join(_LONE_BRACES[c] if i in lone else _BIBTEX_ESCAPES.get(c, c) for i, c in enumerate(text))


def _bibtex_verbatim(text: str) -> str:
    """A DOI or an address for a BibTeX field.

    LaTeX packages read these fields as they stand, so nothing in them is
    escaped. BibTeX still counts their braces, though, and one with no partner
    would leave the field open or close it early. Such a brace is written as
    %7B or %7D, the way a web address writes a brace, so a link made from the
    field still leads to the same place.
    """
    lone = _lone_braces(text)
    return "".join(("%7B" if c == "{" else "%7D") if i in lone else c for i, c in enumerate(text))


def _key_suffix(n: int) -> str:
    """a, b, … z, aa, ab, …"""
    s = ""
    while n >= 0:
        s = chr(97 + n % 26) + s
        n = n // 26 - 1
    return s


def _bibtex_keys(docs: list[dict]) -> list[str]:
    """A citation key for each record: its ERIC number, which is unique.

    Only the number's letters and digits go in, because a comma, a brace or a
    space in a key breaks the entry it heads; a record with nothing usable
    gets "eric". No two keys are the same whatever their case (BibTeX does not
    tell "EJ1" from "ej1", and drops the second of a pair): one that is taken
    gets a, b, c… after it.
    """
    used: set[str] = set()
    keys = []
    for doc in docs:
        base = re.sub(r"[^A-Za-z0-9]", "", _text(doc.get("id"))) or "eric"
        key, n = base, 0
        while key.lower() in used:
            key = base + _key_suffix(n)
            n += 1
        used.add(key.lower())
        keys.append(key)
    return keys


def _to_bibtex(doc: dict, key: Optional[str] = None) -> str:
    """Convert an ERIC record to BibTeX format.

    `key` is the entry's citation key; left out, it is the record's own (see
    _bibtex_keys). A file of several records passes each one's key, so that no
    two entries share one.
    """
    if key is None:
        key = _bibtex_keys([doc])[0]
    eric_id = _text(doc.get("id")).replace(" ", "")
    _, entry_type = _doc_type(doc)
    source = _text(doc.get("source"))

    fields: list[tuple[str, str]] = []
    authors = " and ".join(_items(doc.get("author")))
    if authors:
        fields.append(("author", authors))
    fields.append(("title", _text(doc.get("title"))))
    year = _text(doc.get("publicationdateyear"))
    if year:
        fields.append(("year", year))
    if source:
        venue = {
            "article": "journal",
            "inproceedings": "booktitle",
            "book": "publisher",
            "phdthesis": "school",
            "mastersthesis": "school",
            "misc": "howpublished",
        }.get(entry_type, "institution")
        fields.append((venue, source))
    if entry_type == "article":
        citation = _parse_sourceid(_text(doc.get("sourceid")))
        if citation.get("volume"):
            fields.append(("volume", citation["volume"]))
        if citation.get("issue"):
            fields.append(("number", citation["issue"]))
        if citation.get("start_page"):
            pages = citation["start_page"]
            if citation.get("end_page"):
                pages += f"--{citation['end_page']}"
            fields.append(("pages", pages))
    abstract = _text(doc.get("description"))
    if abstract:
        fields.append(("abstract", abstract))
    keywords = _text(doc.get("subject"), ", ")
    if keywords:
        fields.append(("keywords", keywords))
    issn = _text(_serial_numbers(doc.get("issn")), ", ")
    if issn:
        fields.append(("issn", issn))
    isbn = _text(_serial_numbers(doc.get("isbn")), ", ")
    if isbn:
        fields.append(("isbn", isbn))
    doi = _doi(doc)
    if doi:
        fields.append(("doi", doi))
    url = _text(doc.get("url")) or f"https://eric.ed.gov/?id={eric_id}"
    fields.append(("url", url))
    fields.append(("note", f"ERIC Number: {eric_id}"))

    lines = [f"@{entry_type}{{{key},"]
    for name, value in fields:
        # DOIs and URLs are not escaped: LaTeX packages read them as they stand
        text = _bibtex_verbatim(value) if name in ("doi", "url") else _bibtex_escape(value)
        lines.append(f"  {name} = {{{text}}},")
    lines.append("}")
    return "\n".join(lines)


async def _records_for_export(eric_ids: Optional[list[str]]) -> tuple[list[dict], list[str]]:
    """The records to export: the ones named, or the most recent results.

    Returns the records and the IDs that ERIC did not return.
    """
    if not eric_ids:
        return _last_results, []
    wanted = list(dict.fromkeys(i.strip().upper() for i in eric_ids if i and i.strip()))
    invalid = [i for i in wanted if not ERIC_ID_PATTERN.match(i)]
    if invalid:
        raise ValueError(f"Not ERIC IDs (expected e.g. EJ1234567 or ED654321): {', '.join(invalid)}")
    held = {_text(d.get("id")): d for d in _last_results}
    found = {i: held[i] for i in wanted if i in held}
    missing = [i for i in wanted if i not in found]
    for offset in range(0, len(missing), 50):
        batch = missing[offset:offset + 50]
        data = await _get({
            "search": f"id:({' OR '.join(batch)})",
            "rows": len(batch),
            "fields": ",".join(DEFAULT_FIELDS),
        })
        for doc in data.get("response", {}).get("docs", []):
            found[_text(doc.get("id"))] = doc
    return [found[i] for i in wanted if i in found], [i for i in wanted if i not in found]


# ── Tools ──────────────────────────────────────────────────────────────────


@mcp.tool()
async def eric_search(
    query: str,
    search_type: str = "keyword",
    peer_reviewed: bool = False,
    full_text_only: bool = False,
    year_from: Optional[str] = None,
    year_to: Optional[str] = None,
    education_level: Optional[str] = None,
    count: int = 25,
    start: int = 0,
) -> str:
    """
    Search the ERIC education research database.

    Args:
        query: Search terms or ERIC advanced query. In a keyword search ERIC
               matches records containing ANY of the words and ranks those
               with more of them first; put a phrase in quotes or join words
               with AND to require all of them
               (e.g. '"flipped classroom" AND engagement').
        search_type: One of: keyword, title, author, subject, source, advanced.
                     - keyword: searches all fields (default)
                     - title: searches the title field for the phrase
                     - author: searches the author field
                     - subject: searches ERIC descriptors (controlled vocabulary)
                     - source: searches by journal or publisher name
                     - advanced: pass a raw ERIC query (e.g. subject:"Blended Learning" AND author:"Smith")
        peer_reviewed: If True, limit to peer-reviewed content.
        full_text_only: If True, limit to items with full text available on ERIC.
        year_from: Start year filter (e.g. "2020").
        year_to: End year filter (e.g. "2025").
        education_level: Filter by education level (e.g. "Higher Education",
                         "Elementary Education", "Early Childhood Education").
        count: Number of results (max 200, default 25).
        start: Starting offset for pagination.
    """
    global _last_results

    try:
        search = _build_search(
            query, search_type, peer_reviewed, full_text_only,
            year_from, year_to, education_level,
        )
    except ValueError as e:
        return f"Invalid search: {e}"

    rows = max(1, min(count, MAX_ROWS))
    start = max(0, start)

    params = {
        "search": search,
        "rows": rows,
        "start": start,
        "fields": ",".join(DEFAULT_FIELDS),
    }

    try:
        data = await _get(params)
    except Exception as e:
        return _failure(e)

    response = data.get("response", {})
    total = response.get("numFound", 0)
    docs = response.get("docs", [])

    if not docs:
        if total:
            return f"No results on this page: {total:,} records match, and start={start} is past the last one."
        return f"No results found for: {search}"

    _last_results = docs

    lines = [f"**ERIC Search Results** — {total:,} total (showing {start + 1}–{start + len(docs)})\n"]
    lines.append(f"Query: `{search}`\n")

    for i, doc in enumerate(docs, start + 1):
        lines.append(f"---\n### {i}. {_format_record(doc)}\n")

    if total > start + len(docs):
        lines.append(f"\n*Use start={start + len(docs)} to see the next page of results.*")

    return "\n".join(lines)


@mcp.tool()
async def eric_get_record(eric_id: str) -> str:
    """
    Retrieve full metadata for a specific ERIC record by its ID.

    Args:
        eric_id: The ERIC accession number (e.g. "EJ1234567" or "ED654321").
    """
    global _last_results

    eric_id = eric_id.strip().upper()
    if not ERIC_ID_PATTERN.match(eric_id):
        return f"Not an ERIC ID: {eric_id!r}. ERIC IDs look like EJ1234567 or ED654321."

    params = {
        "search": f"id:{eric_id}",
        "rows": 1,
        "fields": ",".join(ALL_FIELDS),
    }

    try:
        data = await _get(params)
    except Exception as e:
        return _failure(e)

    docs = data.get("response", {}).get("docs", [])
    if not docs:
        return f"No record found for ERIC ID: {eric_id}"

    doc = docs[0]
    _last_results = [doc]

    return _format_record(doc, verbose=True)


@mcp.tool()
async def eric_thesaurus_search(term: str, count: int = 25) -> str:
    """
    Search for ERIC Thesaurus descriptors used in a topic area.

    This searches for records matching the term and extracts the ERIC
    descriptors (controlled vocabulary) most commonly assigned to those
    records. Useful for discovering the official ERIC subject terms for
    a topic, which can then be used in subject: searches for more precise
    results.

    Args:
        term: A topic or keyword to explore (e.g. "curiosity", "flipped classroom").
        count: Number of records to sample descriptors from (max 200).
    """
    if not term.strip():
        return "Invalid search: term is empty"
    rows = max(1, min(count, MAX_ROWS))
    params = {
        "search": term,
        "rows": rows,
        "fields": "subject",
    }

    try:
        data = await _get(params)
    except Exception as e:
        return _failure(e)

    response = data.get("response", {})
    total = response.get("numFound", 0)
    docs = response.get("docs", [])

    if not docs:
        return f"No records found for: {term}"

    # Count descriptor frequency
    freq: dict[str, int] = {}
    for doc in docs:
        for s in _items(doc.get("subject")):
            freq[s] = freq.get(s, 0) + 1

    # Sort by frequency
    sorted_descriptors = sorted(freq.items(), key=lambda x: (-x[1], x[0]))

    lines = [
        f"**ERIC Descriptors for \"{term}\"**",
        f"Sampled from {len(docs)} of {total:,} matching records.\n",
        "| Descriptor | Frequency |",
        "|---|---|",
    ]
    for desc, count_val in sorted_descriptors[:40]:
        lines.append(f"| {desc} | {count_val} |")

    lines.append(
        f"\n*Use these descriptors with `eric_search(query='...', search_type='subject')` "
        f"for precise, controlled-vocabulary searches.*"
    )
    return "\n".join(lines)


@mcp.tool()
async def eric_author_search(
    author: str,
    query: Optional[str] = None,
    peer_reviewed: bool = False,
    year_from: Optional[str] = None,
    count: int = 25,
    start: int = 0,
) -> str:
    """
    Search ERIC for works by a specific author, optionally filtered by topic.

    Args:
        author: Author name (e.g. "Kashdan, Todd" or "Loewenstein").
        query: Optional additional keywords to narrow results.
        peer_reviewed: Limit to peer-reviewed content.
        year_from: Start year filter.
        count: Number of results (max 200).
        start: Starting offset for pagination.
    """
    if not author.strip():
        return "Invalid search: author is empty"
    search = f"author:{_quote(author.strip())}"
    if query and query.strip():
        search += f" AND ({query.strip()})"

    return await eric_search(
        query=search,
        search_type="advanced",
        peer_reviewed=peer_reviewed,
        year_from=year_from,
        count=count,
        start=start,
    )


@mcp.tool()
async def eric_export_ris(eric_ids: Optional[list[str]] = None) -> str:
    """
    Export ERIC records as RIS format.
    Import into Zotero: File → Import → paste or save as .ris file.

    Args:
        eric_ids: Optional ERIC IDs of the records to export
                  (e.g. ["EJ1234567", "ED654321"]). Leave out to export the
                  most recent search results.
    """
    try:
        docs, missing = await _records_for_export(eric_ids)
    except ValueError as e:
        return str(e)
    except Exception as e:
        return _failure(e)
    if not docs:
        if missing:
            return f"Not found in ERIC: {', '.join(missing)}"
        return "No recent search results to export. Run a search first."

    output = "\n\n".join(_to_ris(doc) for doc in docs)
    if missing:
        output = f"Not found in ERIC, so not in the export: {', '.join(missing)}\n\n{output}"
    return output


@mcp.tool()
async def eric_export_bibtex(eric_ids: Optional[list[str]] = None) -> str:
    """
    Export ERIC records as BibTeX format.

    Args:
        eric_ids: Optional ERIC IDs of the records to export
                  (e.g. ["EJ1234567", "ED654321"]). Leave out to export the
                  most recent search results.
    """
    try:
        docs, missing = await _records_for_export(eric_ids)
    except ValueError as e:
        return str(e)
    except Exception as e:
        return _failure(e)
    if not docs:
        if missing:
            return f"Not found in ERIC: {', '.join(missing)}"
        return "No recent search results to export. Run a search first."

    output = "\n\n".join(_to_bibtex(doc, key) for doc, key in zip(docs, _bibtex_keys(docs)))
    if missing:
        output = f"% Not found in ERIC, so not in the export: {', '.join(missing)}\n\n{output}"
    return output


# ── Server entry point ────────────────────────────────────────────────────

if __name__ == "__main__":
    logger.info("Starting ERIC MCP Server...")
    logger.info("ERIC API: https://api.ies.ed.gov/eric/ (no key required)")
    mcp.run()
