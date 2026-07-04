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
            "command": "/Users/curious/eric-mcp-server/venv/bin/python3",
            "args": ["/Users/curious/eric-mcp-server/server.py"]
        }
    }
}
"""

import json
import logging
from typing import Optional

import httpx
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
    "sponsor", "identifiersgeo",
]

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("eric-mcp")

mcp = FastMCP("ERIC")

# Store last results for export
_last_results: list[dict] = []

# ── Helpers ────────────────────────────────────────────────────────────────


async def _get(params: dict) -> dict:
    """Make a request to the ERIC API."""
    params.setdefault("format", "json")
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(API_BASE, params=params)
        resp.raise_for_status()
        return resp.json()


def _clean(value):
    """Clean list or empty values from ERIC API responses."""
    if isinstance(value, list):
        filtered = [v for v in value if v and v != ""]
        if not filtered:
            return None
        return "; ".join(str(v) for v in filtered)
    if value == "" or value == []:
        return None
    return value


def _format_record(doc: dict, verbose: bool = False) -> str:
    """Format a single ERIC record for display."""
    lines = []
    eric_id = doc.get("id", "Unknown")
    title = doc.get("title", "No title")
    authors = _clean(doc.get("author"))
    source = doc.get("source", "")
    year = doc.get("publicationdateyear", "")
    peer = doc.get("peerreviewed", "")
    pub_type = _clean(doc.get("publicationtype"))
    edu_level = _clean(doc.get("educationlevel"))
    descriptors = _clean(doc.get("subject"))
    abstract = doc.get("description", "")
    fulltext = doc.get("e_fulltextauth", "")
    url = doc.get("url", "")
    issn = doc.get("issn", "")
    isbn = doc.get("isbn", "")
    institution = doc.get("institution", "")
    sponsor = _clean(doc.get("sponsor"))
    language = doc.get("language", "")
    geo = _clean(doc.get("identifiersgeo"))

    lines.append(f"**{title}**")
    if authors:
        lines.append(f"Authors: {authors}")
    if source and year:
        lines.append(f"Source: {source}, {year}")
    elif source:
        lines.append(f"Source: {source}")
    elif year:
        lines.append(f"Year: {year}")

    lines.append(f"ERIC Number: {eric_id}")

    tags = []
    if peer == "T":
        tags.append("Peer-Reviewed")
    if fulltext == "T":
        tags.append("Full Text on ERIC")
    if pub_type:
        tags.append(pub_type)
    if tags:
        lines.append(f"Type: {' | '.join(tags)}")

    if edu_level:
        lines.append(f"Education Level: {edu_level}")
    if language and language != "English":
        lines.append(f"Language: {language}")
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
    if fulltext == "T" and eric_id.startswith("ED"):
        lines.append(f"Full Text: https://files.eric.ed.gov/fulltext/{eric_id}.pdf")

    if verbose and abstract:
        lines.append(f"\nAbstract: {abstract}")
    if verbose and descriptors:
        lines.append(f"\nDescriptors: {descriptors}")

    return "\n".join(lines)


def _to_ris(doc: dict) -> str:
    """Convert an ERIC record to RIS format."""
    eric_id = doc.get("id", "")
    pub_type = _clean(doc.get("publicationtype")) or ""

    # Map ERIC publication types to RIS types
    if "Journal Articles" in pub_type:
        ris_type = "JOUR"
    elif "Books" in pub_type:
        ris_type = "BOOK"
    elif "Dissertations" in pub_type or "Theses" in pub_type:
        ris_type = "THES"
    elif "Reports" in pub_type:
        ris_type = "RPRT"
    elif "Speeches" in pub_type or "Conference" in pub_type:
        ris_type = "CONF"
    else:
        ris_type = "GEN"

    lines = [f"TY  - {ris_type}"]

    # Title
    title = doc.get("title", "")
    if title:
        lines.append(f"TI  - {title}")

    # Authors
    authors = doc.get("author")
    if authors and isinstance(authors, list):
        for a in authors:
            if a:
                lines.append(f"AU  - {a}")
    elif authors:
        lines.append(f"AU  - {authors}")

    # Year
    year = doc.get("publicationdateyear", "")
    if year:
        lines.append(f"PY  - {year}")
        lines.append(f"DA  - {year}///")

    # Source / journal
    source = doc.get("source", "")
    if source:
        if ris_type == "JOUR":
            lines.append(f"JO  - {source}")
            lines.append(f"T2  - {source}")
        else:
            lines.append(f"PB  - {source}")

    # Abstract
    abstract = doc.get("description", "")
    if abstract:
        lines.append(f"AB  - {abstract}")

    # Keywords / ERIC descriptors
    subjects = doc.get("subject")
    if subjects and isinstance(subjects, list):
        for s in subjects:
            if s:
                lines.append(f"KW  - {s}")
    elif subjects:
        lines.append(f"KW  - {subjects}")

    # ISSN
    issn = doc.get("issn", "")
    if issn:
        lines.append(f"SN  - {issn}")

    # ISBN
    isbn = doc.get("isbn", "")
    if isbn:
        lines.append(f"SN  - {isbn}")

    # Language
    lang = doc.get("language", "")
    if lang:
        lines.append(f"LA  - {lang}")

    # URL
    url = doc.get("url", "")
    if url:
        lines.append(f"UR  - {url}")

    # ERIC link
    lines.append(f"UR  - https://eric.ed.gov/?id={eric_id}")

    # Full text PDF link
    fulltext = doc.get("e_fulltextauth", "")
    if fulltext == "T" and eric_id.startswith("ED"):
        lines.append(f"L1  - https://files.eric.ed.gov/fulltext/{eric_id}.pdf")

    # ERIC number as accession number
    lines.append(f"AN  - {eric_id}")

    # Database
    lines.append("DB  - ERIC")

    lines.append("ER  -")
    return "\n".join(lines)


def _to_bibtex(doc: dict) -> str:
    """Convert an ERIC record to BibTeX format."""
    eric_id = doc.get("id", "").replace(" ", "")
    pub_type = _clean(doc.get("publicationtype")) or ""
    year = doc.get("publicationdateyear", "")
    title = doc.get("title", "")
    source = doc.get("source", "")
    abstract = doc.get("description", "")
    url = doc.get("url", "")
    issn = doc.get("issn", "")
    isbn = doc.get("isbn", "")

    # Entry type
    if "Journal Articles" in pub_type:
        entry_type = "article"
    elif "Books" in pub_type:
        entry_type = "book"
    elif "Dissertations" in pub_type or "Theses" in pub_type:
        entry_type = "phdthesis"
    elif "Speeches" in pub_type or "Conference" in pub_type:
        entry_type = "inproceedings"
    else:
        entry_type = "techreport"

    # Authors
    authors = doc.get("author")
    if isinstance(authors, list):
        author_str = " and ".join(a for a in authors if a)
    elif authors:
        author_str = str(authors)
    else:
        author_str = ""

    # Descriptors as keywords
    subjects = doc.get("subject")
    if isinstance(subjects, list):
        kw_str = ", ".join(s for s in subjects if s)
    elif subjects:
        kw_str = str(subjects)
    else:
        kw_str = ""

    lines = [f"@{entry_type}{{{eric_id},"]
    if author_str:
        lines.append(f"  author = {{{author_str}}},")
    lines.append(f"  title = {{{title}}},")
    if year:
        lines.append(f"  year = {{{year}}},")
    if entry_type == "article" and source:
        lines.append(f"  journal = {{{source}}},")
    elif source:
        lines.append(f"  institution = {{{source}}},")
    if abstract:
        lines.append(f"  abstract = {{{abstract}}},")
    if kw_str:
        lines.append(f"  keywords = {{{kw_str}}},")
    if issn:
        lines.append(f"  issn = {{{issn}}},")
    if isbn:
        lines.append(f"  isbn = {{{isbn}}},")
    if url:
        lines.append(f"  url = {{{url}}},")
    lines.append(f"  note = {{ERIC Number: {eric_id}}},")
    lines.append("}")
    return "\n".join(lines)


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
        query: Search terms or ERIC advanced query.
        search_type: One of: keyword, title, author, subject, source, advanced.
                     - keyword: searches all fields (default)
                     - title: searches the title field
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

    # Build search string
    if search_type == "title":
        search = f'title:"{query}"'
    elif search_type == "author":
        search = f'author:"{query}"'
    elif search_type == "subject":
        search = f'subject:"{query}"'
    elif search_type == "source":
        search = f'source:"{query}"'
    elif search_type == "advanced":
        search = query
    else:
        search = query

    # Add filters
    if peer_reviewed:
        search += " AND peerreviewed:T"
    if full_text_only:
        search += " AND e_fulltextauth:T"
    if year_from and year_to:
        if year_from == year_to:
            search += f" AND publicationdateyear:{year_from}"
        else:
            years = " OR ".join(
                f"publicationdateyear:{y}" for y in range(int(year_from), int(year_to) + 1)
            )
            search += f" AND ({years})"
    elif year_from:
        # ERIC doesn't support range queries, so we go up to current year
        years = " OR ".join(
            f"publicationdateyear:{y}" for y in range(int(year_from), 2027)
        )
        search += f" AND ({years})"
    elif year_to:
        years = " OR ".join(
            f"publicationdateyear:{y}" for y in range(1966, int(year_to) + 1)
        )
        search += f" AND ({years})"
    if education_level:
        search += f' AND educationlevel:"{education_level}"'

    rows = min(count, 200)

    params = {
        "search": search,
        "rows": rows,
        "start": start,
        "fields": ",".join(DEFAULT_FIELDS),
    }

    try:
        data = await _get(params)
    except httpx.HTTPStatusError as e:
        return f"ERIC API error: {e.response.status_code} — {e.response.text[:300]}"
    except Exception as e:
        return f"Request failed: {e}"

    response = data.get("response", {})
    total = response.get("numFound", 0)
    docs = response.get("docs", [])

    _last_results = docs

    if not docs:
        return f"No results found for: {search}"

    lines = [f"**ERIC Search Results** — {total:,} total (showing {len(docs)})\n"]
    lines.append(f"Query: `{search}`\n")

    for i, doc in enumerate(docs, start + 1):
        lines.append(f"---\n### {i}. {_format_record(doc)}\n")

    if total > start + len(docs):
        lines.append(f"\n*Use start={start + rows} to see the next page of results.*")

    return "\n".join(lines)


@mcp.tool()
async def eric_get_record(eric_id: str) -> str:
    """
    Retrieve full metadata for a specific ERIC record by its ID.

    Args:
        eric_id: The ERIC accession number (e.g. "EJ1234567" or "ED654321").
    """
    global _last_results

    params = {
        "search": f"id:{eric_id}",
        "rows": 1,
        "fields": ",".join(ALL_FIELDS),
    }

    try:
        data = await _get(params)
    except Exception as e:
        return f"Request failed: {e}"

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
    rows = min(count, 200)
    params = {
        "search": term,
        "rows": rows,
        "fields": "subject",
    }

    try:
        data = await _get(params)
    except Exception as e:
        return f"Request failed: {e}"

    response = data.get("response", {})
    total = response.get("numFound", 0)
    docs = response.get("docs", [])

    if not docs:
        return f"No records found for: {term}"

    # Count descriptor frequency
    freq: dict[str, int] = {}
    for doc in docs:
        subjects = doc.get("subject", [])
        if isinstance(subjects, list):
            for s in subjects:
                if s:
                    freq[s] = freq.get(s, 0) + 1
        elif subjects:
            freq[str(subjects)] = freq.get(str(subjects), 0) + 1

    # Sort by frequency
    sorted_descriptors = sorted(freq.items(), key=lambda x: -x[1])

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
) -> str:
    """
    Search ERIC for works by a specific author, optionally filtered by topic.

    Args:
        author: Author name (e.g. "Kashdan, Todd" or "Loewenstein").
        query: Optional additional keywords to narrow results.
        peer_reviewed: Limit to peer-reviewed content.
        year_from: Start year filter.
        count: Number of results (max 200).
    """
    search = f'author:"{author}"'
    if query:
        search += f" AND {query}"
    if peer_reviewed:
        search += " AND peerreviewed:T"
    if year_from:
        years = " OR ".join(
            f"publicationdateyear:{y}" for y in range(int(year_from), 2027)
        )
        search += f" AND ({years})"

    return await eric_search(
        query=search,
        search_type="advanced",
        count=count,
    )


@mcp.tool()
async def eric_export_ris() -> str:
    """
    Export the most recent ERIC search results as RIS format.
    Import into Zotero: File → Import → paste or save as .ris file.
    """
    if not _last_results:
        return "No recent search results to export. Run a search first."

    ris_blocks = []
    for doc in _last_results:
        ris_blocks.append(_to_ris(doc))

    return "\n\n".join(ris_blocks)


@mcp.tool()
async def eric_export_bibtex() -> str:
    """
    Export the most recent ERIC search results as BibTeX format.
    """
    if not _last_results:
        return "No recent search results to export. Run a search first."

    bib_blocks = []
    for doc in _last_results:
        bib_blocks.append(_to_bibtex(doc))

    return "\n\n".join(bib_blocks)


# ── Server entry point ────────────────────────────────────────────────────

if __name__ == "__main__":
    logger.info("Starting ERIC MCP Server...")
    logger.info("ERIC API: https://api.ies.ed.gov/eric/ (no key required)")
    mcp.run()
