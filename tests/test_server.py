"""Offline tests: the ERIC API is replaced by canned replies.

Run with:  python -m unittest discover -s tests
"""
import asyncio
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import server  # noqa: E402

ARTICLE = {
    "id": "EJ1234567",
    "title": "Students&apos; Civic Writing",
    "author": ["Kalir, Jeremiah H.", "Garcia, Antero"],
    "source": "Journal of Literacy Research",
    "sourceid": "v51 n4 p420-443 Dec 2019",
    "publicationdateyear": 2019,
    "publicationtype": ["Journal Articles", "Reports - Research"],
    "subject": ["Critical Literacy", "Civics"],
    "description": "An abstract with 50% &amp; more.",
    "peerreviewed": "T",
    "e_fulltextauth": 1,
    "issn": ["ISSN-1086-296X"],
    "language": ["English"],
    "url": "http://dx.doi.org/10.1177/1086296X19877208",
}
REPORT = {
    "id": "ED659173",
    "title": "Knocking at the College Door",
    "author": ["Peace Bransberger"],
    "source": "Western Interstate Commission for Higher Education",
    "publicationdateyear": 2022,
    "publicationtype": ["Reports - Research"],
    "e_fulltextauth": 0,
    "isbn": ["979-8-3421-4568-8"],
    "language": ["English", "Spanish"],
}


def run(coro):
    return asyncio.run(coro)


def braces_pair_up(text):
    """BibTeX's own count: every brace, whatever stands before it."""
    depth = 0
    for c in text:
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


class FakeApi:
    """Stands in for server._get and records what was asked."""

    def __init__(self, docs=None, total=None, error=None):
        self.docs = docs or []
        self.total = len(self.docs) if total is None else total
        self.error = error
        self.calls = []

    async def __call__(self, params):
        self.calls.append(dict(params))
        if self.error:
            raise self.error
        return {"response": {"numFound": self.total, "docs": self.docs}}


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.real_get = server._get
        server._last_results = []

    def tearDown(self):
        server._get = self.real_get

    def use(self, **kwargs):
        api = FakeApi(**kwargs)
        server._get = api
        return api


class BuildSearch(unittest.TestCase):
    def test_keyword_alone_is_sent_as_typed(self):
        self.assertEqual(server._build_search("flipped classroom"), "flipped classroom")

    def test_field_searches_are_quoted_phrases(self):
        self.assertEqual(server._build_search("Blended Learning", "subject"), 'subject:"Blended Learning"')
        self.assertEqual(server._build_search('say "hi"', "title"), 'title:"say \\"hi\\""')

    def test_filters_are_added_outside_brackets(self):
        self.assertEqual(
            server._build_search("cats OR dogs", peer_reviewed=True, full_text_only=True),
            "(cats OR dogs) AND peerreviewed:T AND e_fulltextauth:1",
        )

    def test_full_text_filter_is_numeric(self):
        self.assertIn("e_fulltextauth:1", server._build_search("x", full_text_only=True))

    def test_years_are_a_range(self):
        self.assertIn("publicationdateyear:[2020 TO 2022]", server._build_search("x", year_from="2020", year_to="2022"))
        self.assertIn("publicationdateyear:[2020 TO *]", server._build_search("x", year_from=2020))
        self.assertIn("publicationdateyear:[1966 TO 1999]", server._build_search("x", year_to="1999"))
        self.assertIn("publicationdateyear:2021", server._build_search("x", year_from="2021", year_to="2021"))

    def test_bad_years_are_refused(self):
        with self.assertRaises(ValueError):
            server._build_search("x", year_from="last year")
        with self.assertRaises(ValueError):
            server._build_search("x", year_from="2022", year_to="2020")

    def test_education_level_is_quoted(self):
        self.assertTrue(server._build_search("x", education_level="Higher Education").endswith('educationlevel:"Higher Education"'))


class Fields(unittest.TestCase):
    def test_sourceid(self):
        self.assertEqual(
            server._parse_sourceid("v51 n4 p420-443 Dec 2019"),
            {"volume": "51", "issue": "4", "start_page": "420", "end_page": "443"},
        )
        self.assertEqual(server._parse_sourceid("v20 n1 Article 15 2025"), {"volume": "20", "issue": "1", "start_page": "15"})
        self.assertEqual(server._parse_sourceid("v59 n1 e1501 2025"), {"volume": "59", "issue": "1", "start_page": "e1501"})
        self.assertEqual(server._parse_sourceid("v11 n1 Jan 2014"), {"volume": "11", "issue": "1"})
        self.assertEqual(server._parse_sourceid("Ph.D. Dissertation, East Tennessee State University"), {})

    def test_doi_and_numbers(self):
        self.assertEqual(server._doi(ARTICLE), "10.1177/1086296X19877208")
        self.assertIsNone(server._doi({"url": "https://example.org/report.pdf"}))
        self.assertEqual(server._serial_numbers(["ISSN-1086-296X", "EISSN-2773-2339"]), ["1086-296X", "2773-2339"])

    def test_full_text_is_read_from_a_number(self):
        self.assertEqual(server._pdf_url(ARTICLE), "https://files.eric.ed.gov/fulltext/EJ1234567.pdf")
        self.assertIsNone(server._pdf_url(REPORT))


class Formatting(unittest.TestCase):
    def test_record_text(self):
        text = server._format_record(ARTICLE, verbose=True)
        self.assertIn("**Students' Civic Writing**", text)
        self.assertIn("Source: Journal of Literacy Research, v51 n4 p420-443 Dec 2019", text)
        self.assertIn("Peer-Reviewed | Full Text on ERIC | Journal Articles; Reports - Research", text)
        self.assertIn("ISSN: 1086-296X", text)
        self.assertIn("Full Text: https://files.eric.ed.gov/fulltext/EJ1234567.pdf", text)
        self.assertIn("50% & more", text)
        self.assertNotIn("Language:", text)
        self.assertNotIn("[", text)

    def test_other_languages_are_shown(self):
        text = server._format_record(REPORT)
        self.assertIn("Language: Spanish", text)
        self.assertIn("ISBN: 979-8-3421-4568-8", text)
        self.assertNotIn("Full Text", text)

    def test_ris(self):
        ris = server._to_ris(ARTICLE)
        for line in [
            "TY  - JOUR", "TI  - Students' Civic Writing", "AU  - Garcia, Antero", "VL  - 51", "IS  - 4",
            "SP  - 420", "EP  - 443", "SN  - 1086-296X", "DO  - 10.1177/1086296X19877208", "LA  - English",
            "L1  - https://files.eric.ed.gov/fulltext/EJ1234567.pdf", "AN  - EJ1234567", "DB  - ERIC",
        ]:
            self.assertIn(line, ris.split("\n"))
        self.assertTrue(ris.endswith("ER  - "))
        report = server._to_ris(REPORT)
        self.assertIn("TY  - RPRT", report)
        self.assertIn("PB  - Western Interstate Commission for Higher Education", report)
        self.assertNotIn("L1  -", report)

    def test_bibtex(self):
        bib = server._to_bibtex(ARTICLE)
        self.assertTrue(bib.startswith("@article{EJ1234567,"))
        self.assertIn("  journal = {Journal of Literacy Research},", bib)
        self.assertIn("  volume = {51},", bib)
        self.assertIn("  pages = {420--443},", bib)
        self.assertIn("  issn = {1086-296X},", bib)
        self.assertIn("  doi = {10.1177/1086296X19877208},", bib)
        self.assertIn("50\\% \\& more", bib)
        self.assertIn("@techreport{ED659173,", server._to_bibtex(REPORT))


class Tools(ServerTest):
    def test_search_sends_the_query_and_lists_results(self):
        api = self.use(docs=[ARTICLE, REPORT], total=60)
        text = run(server.eric_search("cats", full_text_only=True, count=500, start=25))
        self.assertEqual(api.calls[0]["search"], "(cats) AND e_fulltextauth:1")
        self.assertEqual(api.calls[0]["rows"], 200)
        self.assertIn("sourceid", api.calls[0]["fields"])
        self.assertIn("60 total (showing 26–27)", text)
        self.assertIn("### 26. **Students' Civic Writing**", text)
        self.assertIn("start=27", text)
        self.assertEqual(server._last_results, [ARTICLE, REPORT])

    def test_a_rejected_query_is_reported_not_called_empty(self):
        self.use(error=server.EricAPIError("undefined field nosuchfield"))
        text = run(server.eric_search("nosuchfield:x", search_type="advanced"))
        self.assertIn("ERIC rejected the query: undefined field nosuchfield", text)

    def test_an_empty_search_keeps_the_earlier_results_for_export(self):
        server._last_results = [ARTICLE]
        self.use(docs=[])
        self.assertIn("No results found", run(server.eric_search("zzz")))
        self.assertEqual(server._last_results, [ARTICLE])

    def test_a_failed_search_leaves_nothing_to_export(self):
        import httpx

        failures = [
            server.EricAPIError("undefined field nosuchfield"),
            httpx.ReadTimeout("timed out"),
            httpx.ConnectError("no route to host"),
            ValueError("not JSON"),
        ]
        for error in failures:
            with self.subTest(error=type(error).__name__):
                server._last_results = [ARTICLE]
                self.use(error=error)
                run(server.eric_search("cats"))
                self.assertEqual(server._last_results, [])
                # Not the earlier search's record, passed off as this one's
                for export in (server.eric_export_ris, server.eric_export_bibtex):
                    text = run(export())
                    self.assertIn("No recent search results to export", text)
                    self.assertNotIn("EJ1234567", text)

    def test_a_failed_author_search_leaves_nothing_to_export(self):
        server._last_results = [ARTICLE]
        self.use(error=server.EricAPIError("syntax error"))
        self.assertIn("ERIC rejected the query", run(server.eric_author_search("Garcia, Antero")))
        self.assertEqual(server._last_results, [])

    def test_a_record_request_that_fails_or_finds_nothing_leaves_nothing_to_export(self):
        server._last_results = [ARTICLE]
        self.use(error=server.EricAPIError("syntax error"))
        self.assertIn("ERIC rejected the query", run(server.eric_get_record("ED659173")))
        self.assertEqual(server._last_results, [])

        server._last_results = [ARTICLE]
        self.use(docs=[])
        self.assertIn("No record found for ERIC ID: ED000001", run(server.eric_get_record("ED000001")))
        self.assertEqual(server._last_results, [])
        self.assertIn("No recent search results to export", run(server.eric_export_ris()))

    def test_a_request_refused_before_eric_is_asked_keeps_the_earlier_results(self):
        api = self.use(docs=[REPORT])
        for refused in (
            server.eric_search("cats", year_from="soon"),
            server.eric_search("   "),
            server.eric_author_search("  "),
            server.eric_get_record("id:* OR x"),
        ):
            server._last_results = [ARTICLE]
            run(refused)
            self.assertEqual(server._last_results, [ARTICLE])
        self.assertEqual(api.calls, [])

    def test_the_next_search_that_succeeds_is_remembered_again(self):
        server._last_results = [ARTICLE]
        self.use(error=server.EricAPIError("syntax error"))
        run(server.eric_search("cats"))
        self.use(docs=[REPORT])
        run(server.eric_search("cats"))
        self.assertEqual(server._last_results, [REPORT])
        self.assertIn("AN  - ED659173", run(server.eric_export_ris()))

    def test_named_records_can_be_exported_after_a_failed_search(self):
        server._last_results = [ARTICLE]
        self.use(error=server.EricAPIError("syntax error"))
        run(server.eric_search("cats"))
        api = self.use(docs=[ARTICLE])
        self.assertIn("AN  - EJ1234567", run(server.eric_export_ris(["EJ1234567"])))
        self.assertEqual(api.calls[0]["search"], "id:(EJ1234567)")

    def test_an_export_that_fails_keeps_the_results(self):
        server._last_results = [ARTICLE]
        self.use(error=server.EricAPIError("syntax error"))
        self.assertIn("ERIC rejected the query", run(server.eric_export_ris(["ED659173"])))
        self.assertEqual(server._last_results, [ARTICLE])

    def test_a_failed_descriptor_search_keeps_the_results(self):
        # It never becomes the most recent results, so it does not empty them
        server._last_results = [ARTICLE]
        self.use(error=server.EricAPIError("syntax error"))
        self.assertIn("ERIC rejected the query", run(server.eric_thesaurus_search("civics")))
        self.assertEqual(server._last_results, [ARTICLE])

    def test_bad_year_is_explained(self):
        api = self.use(docs=[ARTICLE])
        self.assertIn("four-digit year", run(server.eric_search("cats", year_from="soon")))
        self.assertEqual(api.calls, [])

    def test_author_search_passes_filters_on(self):
        api = self.use(docs=[ARTICLE])
        run(server.eric_author_search("Garcia, Antero", query="civic OR writing", peer_reviewed=True, year_from="2015"))
        self.assertEqual(
            api.calls[0]["search"],
            '(author:"Antero Garcia"~2 AND (civic OR writing)) AND peerreviewed:T AND publicationdateyear:[2015 TO *]',
        )

    def test_get_record_checks_the_id(self):
        api = self.use(docs=[ARTICLE])
        self.assertIn("Not an ERIC ID", run(server.eric_get_record("id:* OR x")))
        self.assertEqual(api.calls, [])
        self.assertIn("Abstract:", run(server.eric_get_record(" ej1234567 ")))
        self.assertEqual(api.calls[0]["search"], "id:EJ1234567")

    def test_thesaurus_counts_descriptors(self):
        self.use(docs=[{"subject": ["Civics", "Writing"]}, {"subject": ["Civics"]}, {}], total=900)
        text = run(server.eric_thesaurus_search("civic writing"))
        self.assertIn("Sampled from 3 of 900", text)
        self.assertLess(text.index("| Civics | 2 |"), text.index("| Writing | 1 |"))

    def test_export_of_last_results_and_of_named_records(self):
        self.use(docs=[])
        self.assertIn("Run a search first", run(server.eric_export_ris()))
        server._last_results = [ARTICLE]
        self.assertIn("AN  - EJ1234567", run(server.eric_export_ris()))

        api = self.use(docs=[REPORT])
        text = run(server.eric_export_bibtex(["EJ1234567", "ed659173", "ED000001"]))
        self.assertEqual(api.calls[0]["search"], "id:(ED659173 OR ED000001)")
        self.assertLess(text.index("@article{EJ1234567"), text.index("@techreport{ED659173"))
        self.assertIn("Not found in ERIC, so not in the export: ED000001", text)
        self.assertIn("Not ERIC IDs", run(server.eric_export_ris(["nope"])))


class ErrorBody(unittest.TestCase):
    def test_an_error_in_a_200_reply_raises(self):
        class Resp:
            def raise_for_status(self):
                pass

            def json(self):
                return {"error": {"msg": "Invalid Number: T", "code": 400}}

        class Client:
            def __init__(self, **_):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_):
                return False

            async def get(self, *_, **__):
                return Resp()

        real = server.httpx.AsyncClient
        server.httpx.AsyncClient = Client
        try:
            with self.assertRaisesRegex(server.EricAPIError, "Invalid Number: T"):
                run(server._get({"search": "e_fulltextauth:T"}))
        finally:
            server.httpx.AsyncClient = real


class Braces(unittest.TestCase):
    def test_a_brace_without_its_partner_cannot_break_the_file(self):
        # BibTeX counts braces even after a backslash, so "\{" alone left the field open
        for text, written in (
            ("evidence {Ministry, 2004) shows", r"evidence \textbraceleft{}Ministry, 2004) shows"),
            ("a } b", r"a \textbraceright{} b"),
            ("a } b { c", r"a \textbraceright{} b \textbraceleft{} c"),
            ("{a {b} c", r"\textbraceleft{}a \{b\} c"),
            ("a {b} c", r"a \{b\} c"),
        ):
            self.assertEqual(server._bibtex_escape(text), written)
        first = {**ARTICLE, "title": "What the evidence {Ministry, 2004) shows", "description": "A set S = {x} and a stray } here."}
        text = server._to_bibtex(first) + "\n\n" + server._to_bibtex(REPORT)
        self.assertIn(r"  title = {What the evidence \textbraceleft{}Ministry, 2004) shows},", text)
        self.assertIn(r"  abstract = {A set S = \{x\} and a stray \textbraceright{} here.},", text)
        self.assertTrue(braces_pair_up(text), "every brace in the file has its partner")


    def test_a_doi_or_url_is_written_as_it_stands_except_a_brace_without_its_partner(self):
        # LaTeX packages read these fields as they are, so "_", "%", "#" and "&" must not gain a backslash
        for text, written in (
            ("10.1007/978-3-030-12345-6_7", "10.1007/978-3-030-12345-6_7"),
            ("https://example.org/a_b?x=1&y=50%25#top", "https://example.org/a_b?x=1&y=50%25#top"),
            ("10.1000/a{b}c", "10.1000/a{b}c"),
            # BibTeX counts the braces all the same; one with no partner is written the way a web address writes it
            ("10.1000/a{b", "10.1000/a%7Bb"),
            ("10.1000/a}b{c", "10.1000/a%7Db%7Bc"),
        ):
            self.assertEqual(server._bibtex_verbatim(text), written)
        first = {**ARTICLE, "url": "http://dx.doi.org/10.1000/a{b_c"}
        second = {**REPORT, "url": "https://example.org/x}y_z"}
        text = server._to_bibtex(first) + "\n\n" + server._to_bibtex(second)
        self.assertIn("  doi = {10.1000/a%7Bb_c},", text)
        self.assertIn("  url = {http://dx.doi.org/10.1000/a%7Bb_c},", text)
        self.assertIn("  url = {https://example.org/x%7Dy_z},", text)
        self.assertIn("  doi = {10.1177/1086296X19877208},", server._to_bibtex(ARTICLE))
        self.assertTrue(braces_pair_up(text), "every brace in the file has its partner")

    def test_a_bibtex_key_holds_only_letters_and_digits_and_no_two_are_the_same(self):
        # Nothing from the ERIC number that could end the key early or unbalance the entry
        odd = [{**ARTICLE, "id": "EJ12,34}5 {67"}, {**REPORT, "id": " ,{}%#\\ "}, {**REPORT, "id": None}]
        self.assertEqual(server._bibtex_keys(odd), ["EJ1234567", "eric", "erica"])
        self.assertTrue(server._to_bibtex(odd[0]).startswith("@article{EJ1234567,\n"))
        # The same key twice would make BibTeX drop the second reference
        same = [ARTICLE, {**ARTICLE, "id": "ej1234567"}, {**ARTICLE, "id": "EJ1234567,"}, REPORT]
        self.assertEqual(server._bibtex_keys(same), ["EJ1234567", "ej1234567a", "EJ1234567b", "ED659173"])
        self.assertEqual([server._key_suffix(n) for n in (0, 25, 26, 27, 701, 702)], ["a", "z", "aa", "ab", "zz", "aaa"])


if __name__ == "__main__":
    unittest.main()
