# ERIC MCP Server

An MCP (Model Context Protocol) server for searching [ERIC](https://eric.ed.gov/) (Education Resources Information Center) — the world's largest education research database with 2M+ records dating back to 1966.

Built with [FastMCP](https://github.com/modelcontextprotocol/python-sdk). No API key required — ERIC is free and open.

## Tools

| Tool | Description |
|------|-------------|
| `eric_search` | Search by keyword, title, author, subject descriptor, or source with filtering |
| `eric_get_record` | Retrieve full metadata for a specific ERIC record by ID |
| `eric_thesaurus_search` | Discover ERIC descriptors (controlled vocabulary) for a topic |
| `eric_author_search` | Search for works by a specific author, with the name in either order |
| `eric_export_ris` | Export the latest results, or records named by ERIC ID, as RIS (for Zotero, EndNote, etc.) |
| `eric_export_bibtex` | Export the latest results, or records named by ERIC ID, as BibTeX |

### Search notes

- A keyword search matches records containing **any** of the words and ranks those with more of them first. Put a phrase in quotes or join words with `AND` to require all of them: `"flipped classroom" AND engagement`.
- Filters: peer-reviewed only, full text on ERIC only, a range of publication years, and education level.
- Up to 200 records per request; page through more with `start`.
- Exports carry volume, issue, pages, DOI, ISSN/ISBN, descriptors, the abstract and, where ERIC holds the full text, a link to the PDF.
- An export with no IDs gives the most recent results. A search or a record request that fails empties them, so an export after a failure cannot hand over an earlier search's records; a search that finds nothing leaves them in place. Records named by ERIC ID can always be exported.

### Authors' names

ERIC lists an author as `Kashdan, Todd` on records up to about 2015 and as `Todd Kashdan` on later ones.

- **Searching:** give the name in either order and both forms are found. A middle name or initial can be left out; a first name must be spelled out, because ERIC does not match `T.` to `Todd`. ERIC has no author identifiers, so a common name matches several people.
- **Exporting:** names are written family name first, whichever way ERIC lists them. Editors and compilers (`Banta, Trudy W., Ed.`) are exported as editors, and an organisation's name is kept whole in BibTeX. `And Others`, which ERIC writes where it left authors out, is dropped from RIS and becomes `and others` in BibTeX.
- **Limits:** a family name of two words with nothing joining them (`Alba Arias Álvarez`) is exported under its last word, and an organisation with no telltale word in its name is read as a person. Classic BibTeX styles print editors only for books and collections, so a report with editors and no authors is listed there without names; biblatex and Zotero read the editors.

## Why ERIC?

Approximately 40% of ERIC's collection is grey literature (reports, white papers, policy studies) not found in other databases. Many items include free full-text PDFs directly from ERIC.

## Setup

### 1. Install

```bash
pip install eric-education-mcp-server
```

The package is `eric-education-mcp-server`. The package called `eric-mcp-server` on PyPI is someone else's project and has nothing to do with ERIC.

Or install from source:

```bash
cd eric-mcp-server
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Add to Claude Desktop

Add this to your `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "eric": {
      "command": "uvx",
      "args": ["eric-education-mcp-server"]
    }
  }
}
```

If you installed from source, run that copy instead:

```json
{
  "mcpServers": {
    "eric": {
      "command": "/path/to/eric-mcp-server/venv/bin/python",
      "args": ["/path/to/eric-mcp-server/server.py"]
    }
  }
}
```

Or if using Claude Code CLI:

```bash
claude mcp add eric uvx eric-education-mcp-server
```

## Usage examples

- "Search ERIC for recent peer-reviewed research on flipped classrooms in higher education"
- "What ERIC descriptors are used for research on student curiosity?"
- "Find grey literature reports on K-12 STEM education from 2020-2024"
- "Get the full record for ED612345 and export it as RIS for Zotero"

## Tests

```bash
python -m unittest discover -s tests
```

The tests replace the ERIC API with canned replies, so they need no network.

## License

MIT

<!-- mcp-name: io.github.SMABoundless/eric -->
