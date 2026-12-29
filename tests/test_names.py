"""Authors' names: in exports, and in an author search. Offline."""

import asyncio
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import server  # noqa: E402

BOOK = {
    "id": "ED111111",
    "title": "Assessment in Practice",
    "author": ["Banta, Trudy W., Ed.", "And Others"],
    "source": "Jossey-Bass",
    "publicationdateyear": 1996,
    "publicationtype": ["Books", "Collected Works - General"],
}


def run(coro):
    return asyncio.run(coro)


def family(name):
    return server._split_name(name)[0]


def split(name):
    """(family, given) or (family, given, suffix), as short as the name allows."""
    parts = server._split_name(name)
    return parts if parts[2] else parts[:2]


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


class SplitName(unittest.TestCase):
    def test_a_name_is_split_at_its_last_word_with_the_particles_before_it(self):
        self.assertEqual(split("Heather Piwowar"), ("Piwowar", "Heather"))
        self.assertEqual(split("  Jason   R Priem "), ("Priem", "Jason R"))
        self.assertEqual(family("Ludo van der Waltman"), "van der Waltman")
        self.assertEqual(family("Miriam Di Nunzio"), "Di Nunzio")
        self.assertEqual(family("Yves VAN DE PEER"), "VAN DE PEER")
        self.assertEqual(family("Aziza Al Rawahi"), "Al Rawahi")
        self.assertEqual(family("Iliana Brodziak De Los Reyes"), "De Los Reyes")
        self.assertEqual(family("Ma. Louise Antonette N. De Las Peñas"), "De Las Peñas")
        self.assertEqual(family("Talha bin Sarwar"), "bin Sarwar")
        self.assertEqual(family("Aristotle"), "Aristotle")
        # A particle cannot be the whole given name
        self.assertEqual(split("Van Morrison"), ("Morrison", "Van"))

    def test_a_capital_does_not_make_a_particle_of_a_name(self):
        self.assertEqual(split("Hung Van Nguyen"), ("Nguyen", "Hung Van"))
        self.assertEqual(split("Thi Le Nguyen"), ("Nguyen", "Thi Le"))
        self.assertEqual(family("Wen Bin Wei"), "Wei")
        self.assertEqual(family("Jong Do Seo"), "Seo")
        self.assertEqual(family("Ralph E Horne"), "Horne")
        # A Flemish "Van" is one, though
        self.assertEqual(family("Toon Van Gorp"), "Van Gorp")

    def test_two_family_names_joined_by_a_word_stay_together(self):
        self.assertEqual(split("José Ortega y Gasset"), ("Ortega y Gasset", "José"))
        self.assertEqual(split("Ana Mara de Oliveira e Silva"), ("de Oliveira e Silva", "Ana Mara"))
        self.assertEqual(family("Xavier María Triadó i Ivern"), "Triadó i Ivern")

    def test_a_name_that_ends_in_initials_is_family_name_first(self):
        self.assertEqual(split("Groth P"), ("Groth", "P"))
        self.assertEqual(split("Smith JA"), ("Smith", "JA"))
        self.assertEqual(split("Borovikova E.A."), ("Borovikova", "E.A."))
        self.assertEqual(split("van der Berg J"), ("van der Berg", "J"))
        self.assertEqual(split("Chairma Lakshmi K R"), ("Chairma Lakshmi", "K R"))
        # Capitals that are a family name
        self.assertEqual(split("Eun Young LEE"), ("LEE", "Eun Young"))
        self.assertEqual(split("Xiaopeng LI"), ("LI", "Xiaopeng"))
        self.assertEqual(split("Laiza LIMPIN"), ("LIMPIN", "Laiza"))
        # The initials came first
        self.assertEqual(split("J. K. Rowling"), ("Rowling", "J. K."))
        self.assertEqual(split("S. C"), ("C", "S."))

    def test_a_name_with_a_comma_is_already_in_order_and_a_suffix_is_told_apart(self):
        self.assertEqual(split("Piwowar, Heather"), ("Piwowar", "Heather"))
        self.assertEqual(split("AHMED, MARWA,"), ("AHMED", "MARWA"))
        self.assertEqual(split("Martin Luther King Jr."), ("King", "Martin Luther", "Jr."))
        self.assertEqual(split("Clifford R. Jack, Jr."), ("Jack", "Clifford R.", "Jr."))
        self.assertEqual(split("Jack, Jr., Clifford R."), ("Jack", "Clifford R.", "Jr."))
        self.assertEqual(split("Jack, Clifford R., Jr."), ("Jack", "Clifford R.", "Jr."))
        self.assertEqual(split("Henry Ford II"), ("Ford", "Henry", "II"))
        # ERIC's oldest records are in capitals
        self.assertEqual(split("BREWIN, CHARLES E., JR."), ("BREWIN", "CHARLES E.", "JR."))
        # A stray comma inside the given names
        self.assertEqual(split("Creemers, Bert, P. M."), ("Creemers", "Bert P. M."))

    def test_a_groups_name_is_kept_whole_and_a_persons_is_not_taken_for_one(self):
        for group in [
            "The RESPOND Study Group", "SUNRRISE Study Group", "Interdisciplinary Plant Science Consortium",
            "on behalf of the COACT group", "The UPMC REMAP-COVID Group, on behalf of the REMAP-CAP Investigators",
            "Vaccination60+ study group", "CoDaP investigators", "Directorate-General for Environment",
            "Barcelona Declaration on Open Research Information", "On Behalf Of The SnotWatch Collaboration Group",
            "for the Pediatric Acute & Critical care Medicine Asian Network (PACCMAN)",
            "Upmc Remap-Covid Investigators Remap-Cap Grp", "World Health Organization",
        ]:
            with self.subTest(group=group):
                self.assertEqual(server._split_name(group), (group, "", ""))
                self.assertEqual(server._surname_first(group), group)
        for person, family_name in [
            ("Anna Studyvin", "Studyvin"), ("Jan in 't Veld", "Veld"), ("Phan The Duy", "Duy"),
            ("Phuong The Nguyen", "Nguyen"), ("Marie Curie", "Curie"), ("Teamrat A. Ghezzehei", "Ghezzehei"),
            ("Mark Networkson", "Networkson"),
        ]:
            with self.subTest(person=person):
                self.assertEqual(family(person), family_name)


class Formats(unittest.TestCase):
    def test_ris_gets_the_family_name_first_and_the_suffix_last(self):
        self.assertEqual(server._surname_first("Heather Piwowar"), "Piwowar, Heather")
        self.assertEqual(server._surname_first("Groth P"), "Groth, P")
        self.assertEqual(server._surname_first("Martin Luther King Jr."), "King, Martin Luther, Jr.")
        self.assertEqual(server._surname_first("Jack, Jr., Clifford R."), "Jack, Clifford R., Jr.")
        self.assertEqual(server._surname_first("Plato"), "Plato")

    def test_bibtex_gets_the_suffix_in_the_middle_and_a_group_in_braces(self):
        self.assertEqual(server._bibtex_name("Heather Piwowar"), "Piwowar, Heather")
        self.assertEqual(server._bibtex_name("Martin Luther King Jr."), "King, Jr., Martin Luther")
        self.assertEqual(server._bibtex_name("The RESPOND Study Group"), "{The RESPOND Study Group}")
        self.assertEqual(server._bibtex_name("Smith & Jones Consortium"), r"{Smith \& Jones Consortium}")
        self.assertEqual(server._bibtex_name("Plato"), "Plato", "one word needs no braces")
        # Each part of a person's name is made safe for LaTeX
        self.assertEqual(server._bibtex_name("O_Neil, Sam #2"), r"O\_Neil, Sam \#2")


class Contributors(unittest.TestCase):
    def test_erics_marks_after_a_name_are_read_as_a_role_and_taken_off(self):
        for listed, name in [
            ("Banta, Trudy W., Ed.", "Banta, Trudy W."), ("ELDER, JOSEPH W., ED.", "ELDER, JOSEPH W."),
            ("Evraiff, Lois, Comp.", "Evraiff, Lois"), ("Mafalda Carmo Ed.", "Mafalda Carmo"),
            ("Kibbee, Douglas A. Ed.", "Kibbee, Douglas A."), ("Gibson, Guadalupe, Ed.,", "Gibson, Guadalupe"),
            ("Rebekah Hutton, Editor", "Rebekah Hutton"), ("Mahmoud M. S. Abdallah, Compiler", "Mahmoud M. S. Abdallah"),
            ("Rutherford, Robert B., Jr., Ed.", "Rutherford, Robert B., Jr."), ("Robbins, Ed., Ed.", "Robbins, Ed."),
        ]:
            with self.subTest(listed=listed):
                self.assertEqual(server._read_contributor(listed), (name, "editor"))
        # A contributor or rapporteur goes with the authors, without the mark
        self.assertEqual(server._read_contributor("Stephen May, Contributor"), ("Stephen May", "author"))
        self.assertEqual(
            server._read_contributor("Committee on Law and Justice, Contributor"),
            ("Committee on Law and Justice", "author"),
        )
        self.assertEqual(server._read_contributor("Jennifer Saunders, Rapporteur"), ("Jennifer Saunders", "author"))
        # People called Ed, and names with no mark
        for person in ["Harris, Ed", "Ed Brockenbrough", "Van Dyke, Ed", "Garcia, Antero", "Antero Garcia", "Edwards, Comp"]:
            with self.subTest(person=person):
                self.assertEqual(server._read_contributor(person), (person, "author"))
        name, _ = server._read_contributor("Sloane, Howard N., Jr., Ed.")
        self.assertEqual(server._surname_first(name), "Sloane, Howard N., Jr.")

    def test_a_records_people_are_sorted_into_authors_and_editors_and_and_others_is_not_a_person(self):
        self.assertEqual(
            server._contributors(["Smith, Ann", "Lee Jones", "And Others"]), (["Smith, Ann", "Lee Jones"], [], True)
        )
        self.assertEqual(server._contributors(["Banta, Trudy W., Ed.", "AND OTHERS"]), ([], ["Banta, Trudy W."], True))
        self.assertEqual(
            server._contributors(["Christine E. Sleeter", "Stephen May, Contributor", "Clara Pracana Ed."]),
            (["Christine E. Sleeter", "Stephen May"], ["Clara Pracana"], False),
        )
        self.assertEqual(server._contributors([]), ([], [], False))
        self.assertTrue(server._is_et_al("and others") and server._is_et_al("And Others.") and server._is_et_al("Et al"))
        self.assertFalse(server._is_et_al("Anders Others") or server._is_et_al("Etal Smith"))


class Exports(unittest.TestCase):
    def ris(self, doc):
        return server._to_ris(doc).split("\n")

    def bib(self, **changes):
        return server._to_bibtex({**BOOK, **changes})

    def test_ris_authors_are_family_name_first_whichever_way_eric_lists_them(self):
        doc = {**BOOK, "publicationtype": ["Journal Articles"], "author": ["Garcia, Antero", "Jeremiah H. Kalir", "Cookson, Peter W., Jr."]}
        lines = self.ris(doc)
        self.assertEqual(
            [l for l in lines if l.startswith("AU")],
            ["AU  - Garcia, Antero", "AU  - Kalir, Jeremiah H.", "AU  - Cookson, Peter W., Jr."],
        )

    def test_ris_editors_go_where_a_reference_manager_reads_editors(self):
        # A book with editors only is an edited book, whose AU is its editor
        lines = self.ris(BOOK)
        self.assertIn("TY  - EDBOOK", lines)
        self.assertIn("AU  - Banta, Trudy W.", lines)
        self.assertFalse(any("Others" in l or "Ed." in l for l in lines if l[:2] in ("AU", "A2", "A3")))
        # A book with authors too: A3, because A2 there is the series editor
        lines = self.ris({**BOOK, "author": ["Antero Garcia", "Rebekah Hutton, Editor"]})
        self.assertIn("TY  - BOOK", lines)
        self.assertIn("AU  - Garcia, Antero", lines)
        self.assertIn("A3  - Hutton, Rebekah", lines)
        # Any other type: A2
        lines = self.ris({**BOOK, "publicationtype": ["Reports - Research"], "author": ["Evraiff, Lois, Comp."]})
        self.assertIn("TY  - RPRT", lines)
        self.assertIn("A2  - Evraiff, Lois", lines)
        self.assertFalse(any(l.startswith("AU") for l in lines))

    def test_ris_leaves_and_others_out_and_keeps_a_contributor_with_the_authors(self):
        lines = self.ris({**BOOK, "author": ["Smith, Ann", "Stephen May, Contributor", "And Others"]})
        self.assertEqual([l for l in lines if l.startswith("AU")], ["AU  - Smith, Ann", "AU  - May, Stephen"])

    def test_bibtex_names_are_in_bibtexs_order(self):
        text = self.bib(author=["Antero Garcia", "Cookson, Peter W., Jr.", "And Others"])
        self.assertIn("  author = {Garcia, Antero and Cookson, Jr., Peter W. and others},", text)
        self.assertNotIn("editor", text)

    def test_bibtex_editors_have_their_own_field(self):
        text = self.bib()
        self.assertIn("  editor = {Banta, Trudy W. and others},", text)
        self.assertNotIn("author =", text)
        text = self.bib(author=["Antero Garcia", "Rebekah Hutton, Editor", "And Others"])
        self.assertIn("  author = {Garcia, Antero and others},", text)
        self.assertIn("  editor = {Hutton, Rebekah},", text)

    def test_bibtex_keeps_an_organisations_name_whole(self):
        text = self.bib(author=["National Research Council", "Smith & Jones Consortium", "Plato"])
        self.assertIn(r"  author = {{National Research Council} and {Smith \& Jones Consortium} and Plato},", text)

    def test_a_brace_in_a_name_cannot_break_the_file(self):
        for author in ["Smith {x, Ann", "Ann } Smith", "{Smith, Ann}", "National {Research Council", "Lee, Bo}, Ed."]:
            with self.subTest(author=author):
                text = self.bib(author=[author, "Antero Garcia"])
                self.assertTrue(braces_pair_up(text))

    def test_a_record_without_authors_has_no_name_fields(self):
        self.assertFalse(any(l[:2] in ("AU", "A2", "A3") for l in self.ris({**BOOK, "author": None})))
        text = self.bib(author=["And Others"])
        self.assertNotIn("author =", text)
        self.assertNotIn("editor =", text)


class AuthorSearch(unittest.TestCase):
    def test_a_name_is_sent_given_name_first_with_room_for_either_order(self):
        self.assertEqual(server._author_clause("Aleven, Vincent"), 'author:"Vincent Aleven"~2')
        self.assertEqual(server._author_clause("Vincent Aleven"), 'author:"Vincent Aleven"~2')
        self.assertEqual(server._author_clause("Laura M. Justice"), 'author:"Laura M. Justice"~3')

    def test_words_are_counted_as_eric_counts_them(self):
        # A hyphenated name and a pair of initials are two words each
        self.assertEqual(server._author_clause("Emrey-Arras, Melissa"), 'author:"Melissa Emrey-Arras"~3')
        self.assertEqual(server._author_clause("Creemers, B. P.M."), 'author:"B. P.M. Creemers"~4')

    def test_a_mark_or_suffix_copied_from_a_record_is_dropped(self):
        self.assertEqual(server._author_clause("Banta, Trudy W., Ed."), 'author:"Trudy W. Banta"~3')
        self.assertEqual(server._author_clause("Cookson, Peter W., Jr."), 'author:"Peter W. Cookson"~3')

    def test_a_surname_alone_or_an_organisation_is_sent_as_typed(self):
        self.assertEqual(server._author_clause("Loewenstein"), 'author:"Loewenstein"')
        self.assertEqual(server._author_clause("National Research Council"), 'author:"National Research Council"')
        # A quotation mark in what was typed cannot end the phrase early
        self.assertEqual(server._author_clause('Bud"Smith'), 'author:"Bud\\"Smith"')

    def test_a_search_by_author_uses_it(self):
        self.assertEqual(server._build_search("Garcia, Antero", "author"), 'author:"Antero Garcia"~2')
        self.assertEqual(
            server._build_search("Garcia, Antero", "author", peer_reviewed=True),
            'author:"Antero Garcia"~2 AND peerreviewed:T',
        )
        # An advanced query is sent as typed
        self.assertEqual(server._build_search('author:"Garcia, Antero"', "advanced"), 'author:"Garcia, Antero"')

    def test_the_author_tool_sends_it(self):
        calls = []

        async def fake_get(params):
            calls.append(params)
            return {"response": {"numFound": 0, "docs": []}}

        real, server._get = server._get, fake_get
        try:
            run(server.eric_author_search("Kashdan, Todd"))
            run(server.eric_author_search("Todd Kashdan", query="curiosity"))
        finally:
            server._get = real
        self.assertEqual(calls[0]["search"], 'author:"Todd Kashdan"~2')
        self.assertEqual(calls[1]["search"], 'author:"Todd Kashdan"~2 AND (curiosity)')


if __name__ == "__main__":
    unittest.main()
