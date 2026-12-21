from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from perseus_cts.models import CitationChunk
from perseus_cts.models.document import LenientTEIDocument
from perseus_cts.cts_resolver import (
    CitationError,
    ConfigurationError,
    CTSResolver as ReferenceParser,
    auto_chunk_units,
    available_refsDecl_ids,
    section_scheme_unit,
    word_count,
)

TEI_NS = "http://www.tei-c.org/ns/1.0"
DATA_DIR = Path(__file__).parent / "data"


def write_xml(tmp_path: Path, xml: str) -> Path:
    p = tmp_path / "test.xml"
    p.write_text(textwrap.dedent(xml), encoding="utf-8")
    return p


APOLOGY_BASE = "urn:cts:greekLit:tlg0059.tlg002.perseus-grc2"

APOLOGY_XML = f"""\
    <?xml version="1.0" encoding="UTF-8"?>
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <teiHeader>
        <encodingDesc>
          <refsDecl xml:id="CTS">
            <citeStructure match="/tei:TEI/tei:text/tei:body" use="@xml:base">
              <citeStructure unit="section" delim=":" match="tei:div[@type='textpart']" use="@n"/>
            </citeStructure>
          </refsDecl>
        </encodingDesc>
      </teiHeader>
      <text>
        <body xml:base="{APOLOGY_BASE}">
          <div type="textpart" subtype="section" n="17"><p>ὅτι μέν...</p></div>
          <div type="textpart" subtype="section" n="18"><p>τοῦτο...</p></div>
          <div type="textpart" subtype="section" n="19"><p>ἴσως...</p></div>
        </body>
      </text>
    </TEI>
"""

THUCYDIDES_BASE = "urn:cts:greekLit:tlg0003.tlg001.perseus-grc2"

THUCYDIDES_XML = f"""\
    <?xml version="1.0" encoding="UTF-8"?>
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <teiHeader>
        <encodingDesc>
          <refsDecl xml:id="CTS">
            <citeStructure match="/tei:TEI/tei:text/tei:body" use="@xml:base">
              <citeStructure unit="book" delim=":" match="tei:div[@subtype='book']" use="@n">
                <citeStructure unit="chapter" delim="." match="tei:div[@subtype='chapter']" use="@n">
                  <citeStructure unit="section" delim="." match="tei:div[@subtype='section']" use="@n"/>
                </citeStructure>
              </citeStructure>
            </citeStructure>
          </refsDecl>
        </encodingDesc>
      </teiHeader>
      <text>
        <body xml:base="{THUCYDIDES_BASE}">
          <div type="textpart" subtype="book" n="1">
            <div type="textpart" subtype="chapter" n="1">
              <div type="textpart" subtype="section" n="1"><p>Θουκυδίδης...</p></div>
              <div type="textpart" subtype="section" n="2"><p>text</p></div>
              <div type="textpart" subtype="section" n="3"><p>text</p></div>
            </div>
            <div type="textpart" subtype="chapter" n="2">
              <div type="textpart" subtype="section" n="1"><p>text</p></div>
              <div type="textpart" subtype="section" n="2"><p>text</p></div>
            </div>
          </div>
          <div type="textpart" subtype="book" n="2">
            <div type="textpart" subtype="chapter" n="1">
              <div type="textpart" subtype="section" n="1"><p>text</p></div>
            </div>
          </div>
        </body>
      </text>
    </TEI>
"""


@pytest.fixture
def apology_doc(tmp_path):
    return LenientTEIDocument(write_xml(tmp_path, APOLOGY_XML))


@pytest.fixture
def apology_parser(apology_doc):
    return ReferenceParser(apology_doc)


@pytest.fixture
def thucydides_doc(tmp_path):
    return LenientTEIDocument(write_xml(tmp_path, THUCYDIDES_XML))


@pytest.fixture
def thucydides_parser(thucydides_doc):
    return ReferenceParser(thucydides_doc)


BAD_DELIM_BASE = "urn:cts:greekLit:tlg0000.tlg000.test-grc1"

BAD_DELIM_XML = f"""\
    <?xml version="1.0" encoding="UTF-8"?>
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <teiHeader>
        <encodingDesc>
          <refsDecl xml:id="CTS">
            <citeStructure match="/tei:TEI/tei:text/tei:body" use="@xml:base">
              <citeStructure unit="section" delim="." match="tei:div[@type='textpart']" use="@n"/>
            </citeStructure>
          </refsDecl>
        </encodingDesc>
      </teiHeader>
      <text>
        <body xml:base="{BAD_DELIM_BASE}">
          <div type="textpart" n="1"><p>text</p></div>
        </body>
      </text>
    </TEI>
"""


def test_first_level_dot_delim_raises(tmp_path):
    doc = LenientTEIDocument(write_xml(tmp_path, BAD_DELIM_XML))
    with pytest.raises(ConfigurationError, match="delim"):
        ReferenceParser(doc)


class TestWordCount:
    def test_counts_whitespace_delimited_tokens(self):
        from lxml import etree

        el = etree.fromstring("<p>one two three</p>")
        assert word_count(el) == 3

    def test_counts_nested_text(self):
        from lxml import etree

        el = etree.fromstring("<p>one <hi>two three</hi> four</p>")
        assert word_count(el) == 4

    def test_excludes_note_app_rdg_del(self):
        from lxml import etree

        el = etree.fromstring(
            "<p>one two "
            "<note>an editorial note with several words</note>"
            "<app><rdg>alternate reading</rdg></app>"
            "<del>deleted text</del>"
            " three</p>"
        )
        assert word_count(el) == 3

    def test_excluded_element_tail_still_counts(self):
        from lxml import etree

        el = etree.fromstring("<p>one <note>skip me</note> two</p>")
        assert word_count(el) == 2


class TestApologyConstructor:
    def test_no_default_single_cs_succeeds(self, tmp_path):
        xml = f"""\
            <?xml version="1.0" encoding="UTF-8"?>
            <TEI xmlns="http://www.tei-c.org/ns/1.0">
              <teiHeader>
                <encodingDesc>
                  <refsDecl xml:id="CTS">
                    <citeStructure match="/tei:TEI/tei:text/tei:body" use="@xml:base">
                      <citeStructure unit="section" delim=":" match="tei:div[@type='textpart']" use="@n"/>
                    </citeStructure>
                  </refsDecl>
                </encodingDesc>
              </teiHeader>
              <text>
                <body xml:base="{APOLOGY_BASE}">
                  <div type="textpart" n="1"><p>text</p></div>
                </body>
              </text>
            </TEI>
        """
        doc = LenientTEIDocument(write_xml(tmp_path, xml))
        assert ReferenceParser(doc) is not None

    def test_no_cite_structure_raises(self, tmp_path):
        xml = f"""\
            <?xml version="1.0" encoding="UTF-8"?>
            <TEI xmlns="http://www.tei-c.org/ns/1.0">
              <teiHeader>
                <encodingDesc>
                  <refsDecl n="CTS">
                    <cRefPattern n="section" matchPattern="(\\w+)"
                                 replacementPattern="#xpath(...)">
                      <p>section</p>
                    </cRefPattern>
                  </refsDecl>
                </encodingDesc>
              </teiHeader>
              <text>
                <body xml:base="{APOLOGY_BASE}">
                  <div type="textpart" n="1"><p>text</p></div>
                </body>
              </text>
            </TEI>
        """
        doc = LenientTEIDocument(write_xml(tmp_path, xml))
        with pytest.raises(ConfigurationError):
            ReferenceParser(doc)

    def test_body_n_without_xml_base_raises(self, tmp_path):
        xml = f"""\
            <?xml version="1.0" encoding="UTF-8"?>
            <TEI xmlns="http://www.tei-c.org/ns/1.0">
              <teiHeader>
                <encodingDesc>
                  <refsDecl xml:id="CTS">
                    <citeStructure match="/tei:TEI/tei:text/tei:body" use="@xml:base">
                      <citeStructure unit="section" delim=":" match="tei:div[@type='textpart']" use="@n"/>
                    </citeStructure>
                  </refsDecl>
                </encodingDesc>
              </teiHeader>
              <text>
                <body n="{APOLOGY_BASE}">
                  <div type="textpart" n="1"><p>text</p></div>
                </body>
              </text>
            </TEI>
        """
        doc = LenientTEIDocument(write_xml(tmp_path, xml))
        with pytest.raises(ConfigurationError):
            ReferenceParser(doc)

    def test_nonexistent_refsDecl_id_raises(self, apology_doc):
        with pytest.raises(ConfigurationError):
            ReferenceParser(apology_doc, refsDecl_id="no_such_id")

    def test_explicit_refsDecl_id_selects_correct_decl(self, apology_doc):
        assert ReferenceParser(apology_doc, refsDecl_id="CTS") is not None


class TestApologyResolve:
    def test_resolve_known_section(self, apology_parser):
        elem = apology_parser.resolve(f"{APOLOGY_BASE}:17")
        assert elem.get("n") == "17"
        assert elem.get("type") == "textpart"

    def test_resolve_wrong_base_raises(self, apology_parser):
        with pytest.raises(CitationError):
            apology_parser.resolve("urn:cts:greekLit:tlg9999.tlg001.foo:17")

    def test_resolve_nonexistent_section_raises(self, apology_parser):
        with pytest.raises(CitationError):
            apology_parser.resolve(f"{APOLOGY_BASE}:99")


class TestApologyGenerate:
    def test_generate_known_section(self, apology_doc, apology_parser):
        body = apology_doc.root.find(f".//{{{TEI_NS}}}body")
        div_17 = next(d for d in body.findall(f"{{{TEI_NS}}}div") if d.get("n") == "17")
        assert apology_parser.generate(div_17) == f"{APOLOGY_BASE}:17"

    def test_generate_unreachable_element_raises(self, apology_doc, apology_parser):
        p = apology_doc.root.find(f".//{{{TEI_NS}}}p")
        with pytest.raises(CitationError):
            apology_parser.generate(p)


class TestApologyCitations:
    def test_citations_all_levels_count(self, apology_parser):
        assert len(list(apology_parser.citations(depth=-1))) == 3

    def test_citations_depth_zero_same_as_all(self, apology_parser):
        assert len(list(apology_parser.citations(depth=0))) == 3

    def test_citations_document_order(self, apology_parser):
        assert list(apology_parser.citations()) == [
            f"{APOLOGY_BASE}:17",
            f"{APOLOGY_BASE}:18",
            f"{APOLOGY_BASE}:19",
        ]


class TestThucydidesResolve:
    def test_resolve_full_three_level(self, thucydides_parser):
        elem = thucydides_parser.resolve(f"{THUCYDIDES_BASE}:1.1.3")
        assert elem.get("subtype") == "section"
        assert elem.get("n") == "3"
        chapter = elem.getparent()
        assert chapter.get("subtype") == "chapter"
        assert chapter.get("n") == "1"
        book = chapter.getparent()
        assert book.get("subtype") == "book"
        assert book.get("n") == "1"

    def test_resolve_partial_book(self, thucydides_parser):
        elem = thucydides_parser.resolve(f"{THUCYDIDES_BASE}:1")
        assert elem.get("subtype") == "book"
        assert elem.get("n") == "1"

    def test_resolve_partial_chapter(self, thucydides_parser):
        elem = thucydides_parser.resolve(f"{THUCYDIDES_BASE}:1.2")
        assert elem.get("subtype") == "chapter"
        assert elem.get("n") == "2"


class TestThucydidesGenerate:
    def _get(self, doc, **attrs):
        root = doc.root
        for div in root.iter(f"{{{TEI_NS}}}div"):
            if all(div.get(k) == v for k, v in attrs.items()):
                return div
        raise KeyError(attrs)

    def test_generate_section_full_urn(self, thucydides_doc, thucydides_parser):
        book1 = self._get(thucydides_doc, subtype="book", n="1")
        ch1 = next(
            d for d in book1 if d.get("subtype") == "chapter" and d.get("n") == "1"
        )
        sec3 = next(
            d for d in ch1 if d.get("subtype") == "section" and d.get("n") == "3"
        )
        assert thucydides_parser.generate(sec3) == f"{THUCYDIDES_BASE}:1.1.3"

    def test_generate_book_partial_urn(self, thucydides_doc, thucydides_parser):
        book1 = self._get(thucydides_doc, subtype="book", n="1")
        assert thucydides_parser.generate(book1) == f"{THUCYDIDES_BASE}:1"


class TestThucydidesCitations:
    def test_citations_depth_zero_books_only(self, thucydides_parser):
        urns = list(thucydides_parser.citations(depth=0))
        assert urns == [
            f"{THUCYDIDES_BASE}:1",
            f"{THUCYDIDES_BASE}:2",
        ]

    def test_citations_depth_one_books_and_chapters(self, thucydides_parser):
        urns = list(thucydides_parser.citations(depth=1))
        assert len(urns) == 5
        assert f"{THUCYDIDES_BASE}:1" in urns
        assert f"{THUCYDIDES_BASE}:1.1" in urns
        assert f"{THUCYDIDES_BASE}:1.2" in urns
        assert f"{THUCYDIDES_BASE}:2" in urns
        assert f"{THUCYDIDES_BASE}:2.1" in urns

    def test_citations_all_levels_count(self, thucydides_parser):
        assert len(list(thucydides_parser.citations(depth=-1))) == 11

    def test_citations_document_order(self, thucydides_parser):
        urns = list(thucydides_parser.citations(depth=-1))
        assert urns[0] == f"{THUCYDIDES_BASE}:1"
        assert urns[1] == f"{THUCYDIDES_BASE}:1.1"
        assert urns[2] == f"{THUCYDIDES_BASE}:1.1.1"
        assert urns[-1] == f"{THUCYDIDES_BASE}:2.1.1"


class TestTOC:
    def test_returns_list(self, thucydides_parser):
        result = thucydides_parser.toc()
        assert isinstance(result, list)

    def test_top_level_count_equals_book_count(self, thucydides_parser):
        result = thucydides_parser.toc()
        assert len(result) == 2

    def test_top_level_depth_is_zero(self, thucydides_parser):
        result = thucydides_parser.toc()
        assert all(e["depth"] == 0 for e in result)

    def test_top_level_index_is_one_based(self, thucydides_parser):
        result = thucydides_parser.toc()
        assert [e["index"] for e in result] == [1, 2]

    def test_top_level_subtype_is_book(self, thucydides_parser):
        result = thucydides_parser.toc()
        assert all(e["subtype"] == "book" for e in result)

    def test_top_level_label(self, thucydides_parser):
        result = thucydides_parser.toc()
        assert result[0]["label"] == "Book 1"
        assert result[1]["label"] == "Book 2"

    def test_top_level_urn(self, thucydides_parser):
        result = thucydides_parser.toc()
        assert result[0]["urn"] == f"{THUCYDIDES_BASE}:1"
        assert result[1]["urn"] == f"{THUCYDIDES_BASE}:2"

    def test_subpassages_are_chapters(self, thucydides_parser):
        result = thucydides_parser.toc()
        for entry in result[0]["subpassages"]:
            assert entry["subtype"] == "chapter"
            assert entry["depth"] == 1

    def test_chapter_index_restarts_per_book(self, thucydides_parser):
        result = thucydides_parser.toc()
        assert [e["index"] for e in result[0]["subpassages"]] == [1, 2]
        assert [e["index"] for e in result[1]["subpassages"]] == [1]

    def test_chapters_are_the_chunk_level_with_no_section_subpassages(
        self, thucydides_parser
    ):
        # No citeStructure carries n="chunk", so the penultimate level
        # (chapter) is the chunk level (see _find_chunk_cs), and toc()
        # stops there rather than descending into sections.
        result = thucydides_parser.toc()
        chapter = result[0]["subpassages"][0]
        assert chapter["subpassages"] == []

    def test_leaf_subpassages_empty(self, thucydides_parser):
        result = thucydides_parser.toc()
        for chapter in result[0]["subpassages"]:
            assert chapter["subpassages"] == []

    def test_single_level_doc(self, apology_parser):
        result = apology_parser.toc()
        assert len(result) == 3
        assert all(e["depth"] == 0 for e in result)
        assert all(e["subpassages"] == [] for e in result)

    def test_word_count_and_pct_present_at_every_level(self, thucydides_parser):
        # Each section div holds exactly one word, book 1 has 5 sections and
        # book 2 has 1, for a document total of 6.
        result = thucydides_parser.toc()
        book1, book2 = result
        assert book1["word_count"] == 5
        assert book2["word_count"] == 1
        assert book1["pct"] == pytest.approx(83.33, abs=0.01)
        assert book2["pct"] == pytest.approx(16.67, abs=0.01)

        chapter1, chapter2 = book1["subpassages"]
        assert chapter1["word_count"] == 3
        assert chapter2["word_count"] == 2
        assert chapter1["pct"] == pytest.approx(50.0, abs=0.01)

    def test_top_level_pct_sums_to_100(self, thucydides_parser):
        # pct is always relative to the whole document, at every depth --
        # so only top-level siblings (which partition the whole document)
        # are guaranteed to sum to 100.
        result = thucydides_parser.toc()
        assert sum(e["pct"] for e in result) == pytest.approx(100.0, abs=0.01)

    def test_child_pct_sums_to_parent_pct(self, thucydides_parser):
        result = thucydides_parser.toc()
        book1 = result[0]
        child_total = sum(e["pct"] for e in book1["subpassages"])
        assert child_total == pytest.approx(book1["pct"], abs=0.01)

    def test_toc_without_n_attr_uses_idx_for_label_not_urn(self, tmp_path):
        base = "urn:cts:greekLit:tlg0001.tlg001.test"
        xml = textwrap.dedent(f"""\
            <?xml version="1.0" encoding="UTF-8"?>
            <TEI xmlns="{TEI_NS}">
              <teiHeader>
                <encodingDesc>
                  <refsDecl xml:id="CTS">
                    <citeStructure match="/tei:TEI/tei:text/tei:body" use="@xml:base">
                      <citeStructure unit="book" delim=":" match="tei:div[@type='textpart']"/>
                    </citeStructure>
                  </refsDecl>
                </encodingDesc>
              </teiHeader>
              <text>
                <body xml:base="{base}">
                  <div type="textpart"><p>one</p></div>
                  <div type="textpart"><p>two</p></div>
                </body>
              </text>
            </TEI>
        """)
        path = tmp_path / "no_n.xml"
        path.write_text(xml, encoding="utf-8")
        doc = LenientTEIDocument(path)
        result = ReferenceParser(doc).toc()
        assert len(result) == 2
        assert result[0]["label"] == "Book 1"
        assert result[1]["label"] == "Book 2"
        assert result[0]["urn"] == base + ":"
        assert result[1]["urn"] == base + ":"


class TestTOCUnitSchemeMap:
    """With a unit_scheme_map, toc() recurses to the true leaf and stamps
    each entry's target scheme, instead of stopping at the resolver's own
    chunk level (see auto_chunk_units and Chunker.compile)."""

    def test_recurses_past_own_chunk_level_into_sections(self, thucydides_parser):
        # thucydides_parser's own default chunk level is "chapter" (no
        # n="chunk" -> penultimate fallback); passing a map should still
        # surface "section" subpassages beneath each chapter.
        result = thucydides_parser.toc({"chapter": "", "section": "section"})
        chapter = result[0]["subpassages"][0]
        assert [s["subtype"] for s in chapter["subpassages"]] == ["section", "section", "section"]

    def test_entries_carry_scheme_from_map(self, thucydides_parser):
        result = thucydides_parser.toc({"chapter": "", "section": "section"})
        book, chapter = result[0], result[0]["subpassages"][0]
        section = chapter["subpassages"][0]
        assert book["scheme"] is None
        assert chapter["scheme"] == ""
        assert section["scheme"] == "section"

    def test_unmapped_unit_yields_none_scheme(self, thucydides_parser):
        result = thucydides_parser.toc({"chapter": ""})
        chapter = result[0]["subpassages"][0]
        section = chapter["subpassages"][0]
        assert chapter["scheme"] == ""
        assert section["scheme"] is None

    def test_no_map_keeps_old_behavior_and_omits_scheme_key(self, thucydides_parser):
        result = thucydides_parser.toc()
        chapter = result[0]["subpassages"][0]
        assert chapter["subpassages"] == []
        assert "scheme" not in chapter


class TestChunksDivBased:
    def test_returns_citation_chunk_objects(self, thucydides_parser):
        result = list(thucydides_parser.chunks())
        assert all(isinstance(c, CitationChunk) for c in result)

    def test_chunk_count_equals_chapter_count(self, thucydides_parser):
        result = list(thucydides_parser.chunks())
        assert len(result) == 3

    def test_chunks_are_chapter_level(self, thucydides_parser):
        result = list(thucydides_parser.chunks())
        assert all(c.unit == "chapter" for c in result)

    def test_each_chunk_has_one_element(self, thucydides_parser):
        result = list(thucydides_parser.chunks())
        assert all(len(c.elements) == 1 for c in result)

    def test_chunk_urns_are_correct(self, thucydides_parser):
        urns = [c.cts_urn for c in thucydides_parser.chunks()]
        assert urns == [
            f"{THUCYDIDES_BASE}:1.1",
            f"{THUCYDIDES_BASE}:1.2",
            f"{THUCYDIDES_BASE}:2.1",
        ]

    def test_prev_next_navigation(self, thucydides_parser):
        chunks = list(thucydides_parser.chunks())
        assert chunks[0].prev_urn is None
        assert chunks[0].next_urn == f"{THUCYDIDES_BASE}:1.2"
        assert chunks[1].prev_urn == f"{THUCYDIDES_BASE}:1.1"
        assert chunks[1].next_urn == f"{THUCYDIDES_BASE}:2.1"
        assert chunks[2].prev_urn == f"{THUCYDIDES_BASE}:1.2"
        assert chunks[2].next_urn is None

    def test_single_level_uses_that_level(self, apology_parser):
        result = list(apology_parser.chunks())
        assert len(result) == 3
        assert all(c.unit == "section" for c in result)

    def test_chunk_word_count(self, thucydides_parser):
        chunks = list(thucydides_parser.chunks())
        assert [c.word_count for c in chunks] == [3, 2, 1]

    def test_document_word_count(self, thucydides_parser):
        assert thucydides_parser.document_word_count() == 6

    def test_n_chunk_attr_overrides_penultimate(self, tmp_path):
        xml = f"""\
            <?xml version="1.0" encoding="UTF-8"?>
            <TEI xmlns="http://www.tei-c.org/ns/1.0">
              <teiHeader>
                <encodingDesc>
                  <refsDecl xml:id="CTS">
                    <citeStructure match="/tei:TEI/tei:text/tei:body" use="@xml:base">
                      <citeStructure unit="book" delim=":" match="tei:div[@subtype='book']" use="@n">
                        <citeStructure unit="chapter" delim="." match="tei:div[@subtype='chapter']" use="@n">
                          <citeStructure unit="section" delim="." match="tei:div[@subtype='section']" use="@n" n="chunk"/>
                        </citeStructure>
                      </citeStructure>
                    </citeStructure>
                  </refsDecl>
                </encodingDesc>
              </teiHeader>
              <text>
                <body xml:base="{THUCYDIDES_BASE}">
                  <div type="textpart" subtype="book" n="1">
                    <div type="textpart" subtype="chapter" n="1">
                      <div type="textpart" subtype="section" n="1"><p>A</p></div>
                      <div type="textpart" subtype="section" n="2"><p>B</p></div>
                    </div>
                  </div>
                </body>
              </text>
            </TEI>"""
        p = tmp_path / "chunk.xml"
        p.write_text(xml, encoding="utf-8")
        parser = ReferenceParser(LenientTEIDocument(p))
        result = list(parser.chunks())
        assert len(result) == 2
        assert all(c.unit == "section" for c in result)


HERODOTUS_XML = f"""\
    <?xml version="1.0" encoding="UTF-8"?>
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <teiHeader>
        <encodingDesc>
          <refsDecl xml:id="CTS">
            <citeStructure match="/tei:TEI/tei:text/tei:body" use="@xml:base">
              <citeStructure unit="book" delim=":" match="tei:div[@subtype='book']" use="@n">
                <citeStructure unit="chapter" delim="." match="tei:div[@subtype='chapter']" use="@n" n="chunk">
                  <citeStructure unit="section" delim="." match="tei:div[@subtype='section']" use="@n"/>
                </citeStructure>
              </citeStructure>
            </citeStructure>
          </refsDecl>
        </encodingDesc>
      </teiHeader>
      <text>
        <body xml:base="{THUCYDIDES_BASE}">
          <div type="textpart" subtype="book" n="1">
            <div type="textpart" subtype="chapter" n="1">
              <div type="textpart" subtype="section" n="1"><p>a</p></div>
              <div type="textpart" subtype="section" n="2"><p>b</p></div>
            </div>
          </div>
        </body>
      </text>
    </TEI>
"""


# Two-level chapter/section hierarchy with no third "book" level, like
# Aeneas Tacticus's Poliorcetica (tlg0058.tlg001) — too shallow for
# auto_chunk_units' three-level threshold, but "section" should still get
# its own scheme via section_scheme_unit.
POLIORCETICA_BASE = "urn:cts:greekLit:tlg0058.tlg001.perseus-grc2"

POLIORCETICA_XML = f"""\
    <?xml version="1.0" encoding="UTF-8"?>
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <teiHeader>
        <encodingDesc>
          <refsDecl xml:id="CTS">
            <citeStructure match="/tei:TEI/tei:text/tei:body" use="@xml:base">
              <citeStructure unit="chapter" delim=":" match="tei:div[@subtype='chapter']" use="@n">
                <citeStructure unit="section" delim="." match="tei:div[@subtype='section']" use="@n"/>
              </citeStructure>
            </citeStructure>
          </refsDecl>
        </encodingDesc>
      </teiHeader>
      <text>
        <body xml:base="{POLIORCETICA_BASE}">
          <div type="textpart" subtype="chapter" n="1">
            <div type="textpart" subtype="section" n="1"><p>a</p></div>
            <div type="textpart" subtype="section" n="2"><p>b</p></div>
          </div>
        </body>
      </text>
    </TEI>
"""


class TestSectionSchemeUnit:
    """section_scheme_unit always exposes a "section" citeStructure level as
    its own chunk scheme, even below auto_chunk_units' three-level depth
    threshold, unless it's already the configured default chunk level."""

    def test_two_level_chapter_section_yields_section(self, tmp_path):
        p = write_xml(tmp_path, POLIORCETICA_XML)
        doc = LenientTEIDocument(p)
        assert section_scheme_unit(doc) == "section"

    def test_section_already_default_chunk_yields_nothing(self, apology_doc):
        # apology_doc's only citeStructure level *is* "section", so it's
        # already the default chunk level — a second identical scheme would
        # be pointless.
        assert section_scheme_unit(apology_doc) is None

    def test_section_already_deepest_default_yields_nothing(self, tmp_path):
        xml = THUCYDIDES_XML.replace(
            'match="tei:div[@subtype=\'section\']" use="@n"/>',
            'match="tei:div[@subtype=\'section\']" use="@n" n="chunk"/>',
        )
        p = write_xml(tmp_path, xml)
        doc = LenientTEIDocument(p)
        assert section_scheme_unit(doc) is None

    def test_three_level_hierarchy_yields_section(self, thucydides_doc):
        assert section_scheme_unit(thucydides_doc) == "section"

    def test_no_section_level_yields_nothing(self, tmp_path):
        p = write_xml(tmp_path, MILESTONE_XML)
        doc = LenientTEIDocument(p)
        assert section_scheme_unit(doc) is None


class TestAutoChunkUnits:
    """auto_chunk_units derives a depth-based routing scheme for the level
    adjacent to the configured default, without requiring a second refsDecl
    (see canonical-greekLit's hand-written CTS-chapter/CTS-section pairs for
    Thucydides/Herodotus, which this is meant to make unnecessary)."""

    def test_two_level_hierarchy_yields_nothing(self, apology_doc):
        assert auto_chunk_units(apology_doc) == []

    def test_default_at_penultimate_level_yields_deepest_unit(self, thucydides_doc):
        # thucydides_parser has no n="chunk", so the default chunk level is
        # the penultimate ("chapter") — the deeper "section" level is the
        # one worth exposing as an auto scheme.
        assert auto_chunk_units(thucydides_doc) == ["section"]

    def test_default_at_deepest_level_yields_penultimate_unit(self, tmp_path):
        xml = THUCYDIDES_XML.replace(
            'match="tei:div[@subtype=\'section\']" use="@n"/>',
            'match="tei:div[@subtype=\'section\']" use="@n" n="chunk"/>',
        )
        p = write_xml(tmp_path, xml)
        doc = LenientTEIDocument(p)
        assert auto_chunk_units(doc) == ["chapter"]

    def test_default_at_shallower_explicit_level_yields_deepest_unit(self, tmp_path):
        p = write_xml(tmp_path, HERODOTUS_XML)
        doc = LenientTEIDocument(p)
        assert auto_chunk_units(doc) == ["section"]

    def test_single_level_hierarchy_yields_nothing(self, tmp_path):
        p = write_xml(tmp_path, MILESTONE_XML)
        doc = LenientTEIDocument(p)
        assert auto_chunk_units(doc) == []

    def test_chunk_unit_override_chunks_at_that_level(self, thucydides_doc):
        resolver = ReferenceParser(thucydides_doc, chunk_unit="section")
        result = list(resolver.chunks())
        assert all(c.unit == "section" for c in result)
        assert len(result) == 6

    def test_chunk_unit_override_sets_synthetic_refsDecl_id(self, thucydides_doc):
        resolver = ReferenceParser(thucydides_doc, chunk_unit="section")
        assert resolver.refsDecl_id == "CTS-section"

    def test_chunk_unit_override_unknown_unit_raises(self, thucydides_doc):
        resolver = ReferenceParser(thucydides_doc, chunk_unit="paragraph")
        with pytest.raises(ConfigurationError):
            list(resolver.chunks())


MILESTONE_BASE = "urn:cts:myexample:author.work.edition"

MILESTONE_XML = f"""\
    <?xml version="1.0" encoding="UTF-8"?>
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <teiHeader>
        <encodingDesc>
          <refsDecl xml:id="CTS">
            <citeStructure match="//tei:milestone[@unit='card']"
                           unit="card" delim=" " use="@n" n="chunk"/>
          </refsDecl>
        </encodingDesc>
      </teiHeader>
      <text>
        <body xml:base="{MILESTONE_BASE}">
          <milestone unit="card" n="1"/>
          <div><p>card 1 content</p></div>
          <milestone unit="card" n="2"/>
          <div><p>card 2 content</p></div>
          <milestone unit="card" n="3"/>
          <div><p>card 3 content</p></div>
        </body>
      </text>
    </TEI>"""


@pytest.fixture
def milestone_parser(tmp_path):
    p = tmp_path / "milestone.xml"
    p.write_text(MILESTONE_XML, encoding="utf-8")
    return ReferenceParser(LenientTEIDocument(p))


class TestChunksMilestoneBased:
    def test_returns_citation_chunk_objects(self, milestone_parser):
        result = list(milestone_parser.chunks())
        assert all(isinstance(c, CitationChunk) for c in result)

    def test_chunk_count_equals_milestone_count(self, milestone_parser):
        result = list(milestone_parser.chunks())
        assert len(result) == 3

    def test_chunks_are_card_unit(self, milestone_parser):
        result = list(milestone_parser.chunks())
        assert all(c.unit == "card" for c in result)

    def test_chunk_urns(self, milestone_parser):
        urns = [c.cts_urn for c in milestone_parser.chunks()]
        assert urns == [
            f"{MILESTONE_BASE} 1",
            f"{MILESTONE_BASE} 2",
            f"{MILESTONE_BASE} 3",
        ]

    def test_prev_next_navigation(self, milestone_parser):
        chunks = list(milestone_parser.chunks())
        assert chunks[0].prev_urn is None
        assert chunks[0].next_urn == f"{MILESTONE_BASE} 2"
        assert chunks[2].prev_urn == f"{MILESTONE_BASE} 2"
        assert chunks[2].next_urn is None

    def test_each_chunk_contains_correct_content(self, milestone_parser):
        from lxml import etree as _etree

        chunks = list(milestone_parser.chunks())
        divs0 = [
            e for e in chunks[0].elements if _etree.QName(e.tag).localname == "div"
        ]
        assert len(divs0) == 1
        assert divs0[0][0].text == "card 1 content"
        divs1 = [
            e for e in chunks[1].elements if _etree.QName(e.tag).localname == "div"
        ]
        assert divs1[0][0].text == "card 2 content"


INLINE_MILESTONE_BASE = "urn:cts:myexample:author.work.edition"

INLINE_MILESTONE_XML = f"""\
    <?xml version="1.0" encoding="UTF-8"?>
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <teiHeader>
        <encodingDesc>
          <refsDecl xml:id="CTS">
            <citeStructure match="/TEI/text/body" use="@xml:base">
              <citeStructure match="div[@type='book']" use="@n" unit="book" delim=":">
                <citeStructure match=".//milestone[@unit='chapter']" use="@n"
                               unit="chapter" delim="." n="chunk"/>
              </citeStructure>
            </citeStructure>
          </refsDecl>
        </encodingDesc>
      </teiHeader>
      <text>
        <body xml:base="{INLINE_MILESTONE_BASE}">
          <div type="book" n="1">
            <p><milestone unit="chapter" n="1"/>Prose right after the milestone
               <hi>an inline note</hi> and more prose in the same paragraph.</p>
            <p>A second paragraph still in chapter one.</p>
            <p><milestone unit="chapter" n="2"/>Chapter two prose with nothing
               else in its paragraph.</p>
          </div>
        </body>
      </text>
    </TEI>"""


@pytest.fixture
def inline_milestone_parser(tmp_path):
    p = tmp_path / "inline_milestone.xml"
    p.write_text(INLINE_MILESTONE_XML, encoding="utf-8")
    return ReferenceParser(LenientTEIDocument(p))


class TestChunksMilestoneInlineWithinParagraph:
    """A milestone-based chunk boundary is frequently *inside* running
    prose (e.g. a chapter break mid-<p>) rather than a direct sibling of
    the content it delimits. The text immediately following such a
    milestone -- and, symmetrically, up to the next one -- must not be
    lost just because it isn't wrapped in its own element."""

    def test_chunk_count_equals_milestone_count(self, inline_milestone_parser):
        assert len(list(inline_milestone_parser.chunks())) == 2

    def test_first_chunk_includes_text_immediately_after_milestone(
        self, inline_milestone_parser
    ):
        chunks = list(inline_milestone_parser.chunks())
        text = "".join("".join(e.itertext()) for e in chunks[0].elements)
        assert "Prose right after the milestone" in text

    def test_first_chunk_includes_text_after_inline_element(
        self, inline_milestone_parser
    ):
        chunks = list(inline_milestone_parser.chunks())
        text = "".join("".join(e.itertext()) for e in chunks[0].elements)
        assert "and more prose in the same paragraph" in text

    def test_first_chunk_includes_following_paragraph(self, inline_milestone_parser):
        chunks = list(inline_milestone_parser.chunks())
        text = "".join("".join(e.itertext()) for e in chunks[0].elements)
        assert "A second paragraph still in chapter one" in text

    def test_second_chunk_is_not_empty(self, inline_milestone_parser):
        chunks = list(inline_milestone_parser.chunks())
        text = "".join("".join(e.itertext()) for e in chunks[1].elements)
        assert "Chapter two prose" in text


PB_BASE = "urn:cts:greekLit:tlg0084.tlg001.1st1K-grc1"

PB_XML = f"""\
    <?xml version="1.0" encoding="UTF-8"?>
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <teiHeader>
        <encodingDesc>
          <refsDecl xml:id="CTS">
            <citeStructure match="./pb" unit="page" delim=":" use="@n" n="chunk"/>
          </refsDecl>
        </encodingDesc>
      </teiHeader>
      <text>
        <body xml:base="{PB_BASE}">
          <pb n="103"/>
          <l n="1">page 103 content</l>
          <pb n="104"/>
          <l n="2">page 104 content</l>
          <pb n="105"/>
          <l n="3">page 105 content</l>
        </body>
      </text>
    </TEI>"""


@pytest.fixture
def pb_parser(tmp_path):
    p = tmp_path / "pb.xml"
    p.write_text(PB_XML, encoding="utf-8")
    return ReferenceParser(LenientTEIDocument(p))


class TestChunksPageBreakBased:
    def test_returns_citation_chunk_objects(self, pb_parser):
        result = list(pb_parser.chunks())
        assert all(isinstance(c, CitationChunk) for c in result)

    def test_chunk_count_equals_pb_count(self, pb_parser):
        result = list(pb_parser.chunks())
        assert len(result) == 3

    def test_chunks_are_page_unit(self, pb_parser):
        result = list(pb_parser.chunks())
        assert all(c.unit == "page" for c in result)

    def test_chunk_urns(self, pb_parser):
        urns = [c.cts_urn for c in pb_parser.chunks()]
        assert urns == [
            f"{PB_BASE}:103",
            f"{PB_BASE}:104",
            f"{PB_BASE}:105",
        ]

    def test_prev_next_navigation(self, pb_parser):
        chunks = list(pb_parser.chunks())
        assert chunks[0].prev_urn is None
        assert chunks[0].next_urn == f"{PB_BASE}:104"
        assert chunks[2].prev_urn == f"{PB_BASE}:104"
        assert chunks[2].next_urn is None

    def test_each_chunk_contains_the_lines_between_page_breaks(self, pb_parser):
        from lxml import etree as _etree

        chunks = list(pb_parser.chunks())
        lines0 = [
            e for e in chunks[0].elements if _etree.QName(e.tag).localname == "l"
        ]
        assert len(lines0) == 1
        assert lines0[0].text == "page 103 content"
        lines1 = [
            e for e in chunks[1].elements if _etree.QName(e.tag).localname == "l"
        ]
        assert lines1[0].text == "page 104 content"


# ---------------------------------------------------------------------------
# XPath @use support (range URN / drama pattern)
# ---------------------------------------------------------------------------


def test_flat_line_structure_raises_on_chunks(tmp_path):
    base = "urn:cts:greekLit:tlg0000.tlg000.test-grc1"
    xml = textwrap.dedent(f"""\
        <?xml version="1.0" encoding="UTF-8"?>
        <TEI xmlns="{TEI_NS}">
          <teiHeader>
            <encodingDesc>
              <refsDecl xml:id="CTS">
                <citeStructure match="/tei:TEI/tei:text/tei:body" use="@xml:base">
                  <citeStructure unit="line" delim=":" match=".//tei:l" use="@n"/>
                </citeStructure>
              </refsDecl>
            </encodingDesc>
          </teiHeader>
          <text><body xml:base="{base}">
            <div type="episode"><l n="1">one</l><l n="2">two</l></div>
          </body></text>
        </TEI>
    """)
    p = tmp_path / "flat_line.xml"
    p.write_text(xml, encoding="utf-8")
    parser = ReferenceParser(LenientTEIDocument(p))
    with pytest.raises(ConfigurationError, match="unit='line'"):
        list(parser.chunks())


WHOLE_WORK_BASE = "urn:cts:latinLit:phi0000.phi000.test-lat1"

WHOLE_WORK_XML = f"""\
    <?xml version="1.0" encoding="UTF-8"?>
    <TEI xmlns="{TEI_NS}">
      <teiHeader>
        <encodingDesc>
          <refsDecl xml:id="CTS">
            <citeStructure match="/tei:TEI/tei:text/tei:body" use="@xml:base" n="chunk" unit="work">
              <citeStructure unit="line" delim=":" match=".//tei:l" use="@n"/>
            </citeStructure>
          </refsDecl>
        </encodingDesc>
      </teiHeader>
      <text><body xml:base="{WHOLE_WORK_BASE}">
        <l n="1">one</l><l n="2">two</l><l n="3">three</l>
      </body></text>
    </TEI>
"""


@pytest.fixture
def whole_work_parser(tmp_path):
    p = write_xml(tmp_path, WHOLE_WORK_XML)
    return ReferenceParser(LenientTEIDocument(p))


class TestChunkAttrOnRootCiteStructure:
    """n="chunk" on the refsDecl's top-level wrapper citeStructure (e.g. a
    short, undivided work like Horace's Ars Poetica) means: don't descend
    into the child levels at all, treat the whole document as one chunk."""

    def test_yields_exactly_one_chunk(self, whole_work_parser):
        assert len(list(whole_work_parser.chunks())) == 1

    def test_chunk_is_work_unit(self, whole_work_parser):
        chunk = next(whole_work_parser.chunks())
        assert chunk.unit == "work"

    def test_chunk_urn_is_based_on_base_urn(self, whole_work_parser):
        chunk = next(whole_work_parser.chunks())
        assert chunk.cts_urn == f"{WHOLE_WORK_BASE}:1"
        assert chunk.base_urn == WHOLE_WORK_BASE

    def test_chunk_contains_every_line(self, whole_work_parser):
        chunk = next(whole_work_parser.chunks())
        assert [el.get("n") for el in chunk.elements] == ["1", "2", "3"]

    def test_toc_is_empty(self, whole_work_parser):
        assert whole_work_parser.toc() == []


DRAMA_BASE = "urn:cts:greekLit:tlg0000.tlg000.test-grc1"

DRAMA_XML = f"""\
    <?xml version="1.0" encoding="UTF-8"?>
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <teiHeader>
        <encodingDesc>
          <refsDecl xml:id="CTS">
            <citeStructure match="/tei:TEI/tei:text/tei:body" use="@xml:base">
              <citeStructure unit="scene" delim=":"
                             match=".//div[@type='textpart']"
                             use="concat((.//l)[1]/@n, '-', (.//l)[last()]/@n)"
                             n="chunk"/>
              <citeStructure unit="line" delim=":" match=".//l" use="@n"/>
            </citeStructure>
          </refsDecl>
        </encodingDesc>
      </teiHeader>
      <text>
        <body xml:base="{DRAMA_BASE}">
          <div type="textpart" subtype="episode" n="1">
            <l n="1">line one</l>
            <l n="2">line two</l>
            <l n="3">line three</l>
          </div>
          <div type="textpart" subtype="episode" n="2">
            <l n="4">line four</l>
            <l n="5">line five</l>
          </div>
        </body>
      </text>
    </TEI>"""


@pytest.fixture
def drama_parser(tmp_path):
    p = tmp_path / "drama.xml"
    p.write_text(DRAMA_XML, encoding="utf-8")
    return ReferenceParser(LenientTEIDocument(p))


DRAMA_LABELED_XML = f"""\
    <?xml version="1.0" encoding="UTF-8"?>
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <teiHeader>
        <encodingDesc>
          <refsDecl xml:id="CTS">
            <citeStructure match="/tei:TEI/tei:text/tei:body" use="@xml:base">
              <citeStructure unit="scene" delim=":"
                             match="tei:div[@type]"
                             use="concat((.//l)[1]/@n, '-', (.//l)[last()]/@n)"
                             n="chunk"/>
            </citeStructure>
          </refsDecl>
        </encodingDesc>
      </teiHeader>
      <text>
        <body xml:base="{DRAMA_BASE}">
          <div type="episode" n="Prologue">
            <l n="1">line one</l>
            <l n="2">line two</l>
          </div>
          <div type="choral">
            <l n="3">line three</l>
          </div>
        </body>
      </text>
    </TEI>"""


@pytest.fixture
def drama_labeled_parser(tmp_path):
    p = tmp_path / "drama_labeled.xml"
    p.write_text(DRAMA_LABELED_XML, encoding="utf-8")
    return ReferenceParser(LenientTEIDocument(p))


class TestSceneExplicitLabels:
    """An editor-authored @n on a scene-unit div (e.g. n="Prologue") is
    used verbatim as the TOC label instead of the default "Scene 1-2"
    line-range label -- but only for the "scene" unit, and it never
    changes the div's citation URN, which stays line-range-based."""

    def test_explicit_n_used_as_label(self, drama_labeled_parser):
        toc = drama_labeled_parser.toc()
        assert toc[0]["label"] == "Prologue"

    def test_missing_n_falls_back_to_default_label(self, drama_labeled_parser):
        toc = drama_labeled_parser.toc()
        assert toc[1]["label"] == "Scene 3-3"

    def test_explicit_label_does_not_affect_urn(self, drama_labeled_parser):
        toc = drama_labeled_parser.toc()
        assert toc[0]["urn"] == f"{DRAMA_BASE}:1-2"


class TestXPathUse:
    def test_chunk_count_equals_scene_count(self, drama_parser):
        assert len(list(drama_parser.chunks())) == 2

    def test_chunks_are_scene_unit(self, drama_parser):
        assert all(c.unit == "scene" for c in drama_parser.chunks())

    def test_chunk_urns_are_line_ranges(self, drama_parser):
        urns = [c.cts_urn for c in drama_parser.chunks()]
        assert urns == [f"{DRAMA_BASE}:1-3", f"{DRAMA_BASE}:4-5"]

    def test_prev_next_navigation(self, drama_parser):
        chunks = list(drama_parser.chunks())
        assert chunks[0].prev_urn is None
        assert chunks[0].next_urn == f"{DRAMA_BASE}:4-5"
        assert chunks[1].prev_urn == f"{DRAMA_BASE}:1-3"
        assert chunks[1].next_urn is None

    def test_resolve_line_still_works(self, drama_parser):
        elem = drama_parser.resolve(f"{DRAMA_BASE}:3")
        assert elem.text == "line three"

    def test_resolve_line_from_second_scene(self, drama_parser):
        elem = drama_parser.resolve(f"{DRAMA_BASE}:4")
        assert elem.text == "line four"

    def test_generate_line_element(self, drama_parser, tmp_path):
        p = tmp_path / "drama.xml"
        p.write_text(DRAMA_XML, encoding="utf-8")
        doc = LenientTEIDocument(p)
        parser = ReferenceParser(doc)
        line = parser.resolve(f"{DRAMA_BASE}:2")
        assert parser.generate(line) == f"{DRAMA_BASE}:2"

    def test_citations_include_scene_and_line_levels(self, drama_parser):
        urns = list(drama_parser.citations())
        assert f"{DRAMA_BASE}:1-3" in urns
        assert f"{DRAMA_BASE}:1" in urns


# ---------------------------------------------------------------------------
# Trachiniae fixture — passes once the citeStructure is added to the file
# ---------------------------------------------------------------------------

TRACHINIAE_PATH = DATA_DIR / "tlg0011.tlg001.perseus-grc2.xml"
TRACHINIAE_BASE = "urn:cts:greekLit:tlg0011.tlg001.perseus-grc2"


@pytest.fixture
def trachiniae_parser():
    return ReferenceParser(LenientTEIDocument(TRACHINIAE_PATH))


class TestTrachinaeMilestoneChunks:
    def test_resolver_initializes(self, trachiniae_parser):
        assert trachiniae_parser is not None

    def test_chunks_are_scene_unit(self, trachiniae_parser):
        chunks = list(trachiniae_parser.chunks())
        assert all(c.unit == "scene" for c in chunks)

    def test_chunk_urns_are_line_ranges(self, trachiniae_parser):
        urns = [c.cts_urn for c in trachiniae_parser.chunks()]
        assert all("-" in u.split(":")[-1] for u in urns)

    def test_first_chunk_starts_at_line_1(self, trachiniae_parser):
        chunks = list(trachiniae_parser.chunks())
        first_passage = chunks[0].cts_urn.split(":")[-1]
        assert first_passage.startswith("1-")

    def test_resolve_first_line(self, trachiniae_parser):
        elem = trachiniae_parser.resolve(f"{TRACHINIAE_BASE}:1")
        assert elem.get("n") == "1"

    def test_chunks_are_fewer_than_lines(self, trachiniae_parser):
        chunks = list(trachiniae_parser.chunks())
        lines = list(trachiniae_parser.citations(depth=0))
        assert len(chunks) < len(lines)


# ---------------------------------------------------------------------------
# Trachiniae — alternate card-based citeStructure (CTS-card refsDecl)
# ---------------------------------------------------------------------------


@pytest.fixture
def trachiniae_card_parser():
    return ReferenceParser(LenientTEIDocument(TRACHINIAE_PATH), refsDecl_id="CTS-card")


class TestTrachiniaeCardChunks:
    def test_resolver_initializes(self, trachiniae_card_parser):
        assert trachiniae_card_parser is not None

    def test_chunks_are_card_unit(self, trachiniae_card_parser):
        chunks = list(trachiniae_card_parser.chunks())
        assert all(c.unit == "card" for c in chunks)

    def test_chunk_count_equals_card_milestone_count(self, trachiniae_card_parser):
        chunks = list(trachiniae_card_parser.chunks())
        assert len(chunks) == 65

    def test_first_chunk_urn_is_card_one(self, trachiniae_card_parser):
        chunks = list(trachiniae_card_parser.chunks())
        assert chunks[0].cts_urn == f"{TRACHINIAE_BASE}:1"

    def test_card_chunks_are_more_numerous_than_scene_chunks(
        self, trachiniae_card_parser, trachiniae_parser
    ):
        card_chunks = list(trachiniae_card_parser.chunks())
        scene_chunks = list(trachiniae_parser.chunks())
        assert len(card_chunks) > len(scene_chunks)

    def test_toc_is_flat_list_of_card_entries(self, trachiniae_card_parser):
        toc = trachiniae_card_parser.toc()
        assert len(toc) == 65
        assert all(entry["subtype"] == "card" for entry in toc)
        assert all(entry["subpassages"] == [] for entry in toc)
        assert toc[0]["urn"] == f"{TRACHINIAE_BASE}:1"

    def test_citations_yields_every_card_urn(self, trachiniae_card_parser):
        urns = list(trachiniae_card_parser.citations())
        assert len(urns) == 65
        assert urns[0] == f"{TRACHINIAE_BASE}:1"

    def test_resolve_a_card(self, trachiniae_card_parser):
        elem = trachiniae_card_parser.resolve(f"{TRACHINIAE_BASE}:49")
        assert elem.get("n") == "49"

    def test_generate_round_trips_resolve(self, trachiniae_card_parser):
        elem = trachiniae_card_parser.resolve(f"{TRACHINIAE_BASE}:49")
        assert trachiniae_card_parser.generate(elem) == f"{TRACHINIAE_BASE}:49"


class TestAvailableRefsDeclIds:
    def test_trachiniae_declares_both_schemes(self):
        doc = LenientTEIDocument(TRACHINIAE_PATH)
        assert available_refsDecl_ids(doc) == ["CTS", "CTS-card"]

    def test_apology_declares_single_scheme(self, apology_doc):
        assert available_refsDecl_ids(apology_doc) == ["CTS"]


# ---------------------------------------------------------------------------
# A play whose citeStructure declares sibling unit types at the same level
# (act, alongside prologue/epilogue) -- e.g. Shakespeare's TEI encodings,
# whose refsDecl[@xml:id='CTS'] lists <citeStructure unit="act">,
# <citeStructure unit="induction">, <citeStructure unit="prologue">,
# <citeStructure unit="epilogue">, and <citeStructure unit="chorus"> as
# siblings, each independently matched against the body.
# ---------------------------------------------------------------------------

PLAY_BASE = "urn:cts:engLit:play.test"

PLAY_XML = f"""\
    <?xml version="1.0" encoding="UTF-8"?>
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <teiHeader>
        <encodingDesc>
          <refsDecl xml:id="CTS">
            <citeStructure match="/tei:TEI/tei:text/tei:body" use="@xml:base">
              <citeStructure unit="act" delim=":" match="tei:div[@type='act']" use="@n">
                <citeStructure unit="scene" delim="." match="tei:div[@type='scene']"
                               use="@n" n="chunk"/>
              </citeStructure>
              <citeStructure unit="prologue" delim=":" match="tei:div[@type='prologue']"
                             use="@n">
                <citeStructure unit="line" delim="." match="tei:l" use="@n"/>
              </citeStructure>
              <citeStructure unit="epilogue" delim=":" match="tei:div[@type='epilogue']"
                             use="@n"/>
            </citeStructure>
          </refsDecl>
        </encodingDesc>
      </teiHeader>
      <text>
        <body xml:base="{PLAY_BASE}">
          <div type="prologue" n="PRO">
            <l n="1">prologue line</l>
          </div>
          <div type="act" n="1">
            <div type="scene" n="1">
              <l n="1">act 1 scene 1 line</l>
            </div>
          </div>
          <div type="epilogue" n="EPI">
            <l n="1">epilogue line</l>
          </div>
        </body>
      </text>
    </TEI>"""


@pytest.fixture
def play_parser(tmp_path):
    p = write_xml(tmp_path, PLAY_XML)
    return ReferenceParser(LenientTEIDocument(p))


class TestSiblingCiteStructures:
    """toc() must walk every citeStructure sibling at a level (not just
    the first), merging their matches into a single document-ordered list."""

    def test_toc_includes_every_sibling_unit_type(self, play_parser):
        toc = play_parser.toc()
        assert [e["subtype"] for e in toc] == ["prologue", "act", "epilogue"]

    def test_toc_preserves_document_order(self, play_parser):
        toc = play_parser.toc()
        assert [e["urn"] for e in toc] == [
            f"{PLAY_BASE}:PRO",
            f"{PLAY_BASE}:1",
            f"{PLAY_BASE}:EPI",
        ]

    def test_act_subpassages_still_resolve(self, play_parser):
        toc = play_parser.toc()
        act_entry = next(e for e in toc if e["subtype"] == "act")
        assert [s["subtype"] for s in act_entry["subpassages"]] == ["scene"]

    def test_prologue_and_epilogue_are_leaves(self, play_parser):
        toc = play_parser.toc()
        assert toc[0]["subpassages"] == []
        assert toc[2]["subpassages"] == []

    def test_chunks_include_every_sibling_unit_type(self, play_parser):
        """A structural sibling with no explicit n="chunk" (prologue,
        epilogue) still gets its own single chunk -- one per matched div,
        not zero (the branch silently contributing nothing) and not one
        per line (over-descending into prologue's own nested "line"
        citeStructure, present only for optional fine-grained citation --
        see _branch_chunk_cs)."""
        chunks = list(play_parser.chunks())
        assert [c.unit for c in chunks] == ["prologue", "scene", "epilogue"]
        assert [c.cts_urn for c in chunks] == [
            f"{PLAY_BASE}:PRO",
            f"{PLAY_BASE}:1.1",
            f"{PLAY_BASE}:EPI",
        ]

    def test_chunk_prev_next_thread_across_sibling_types(self, play_parser):
        chunks = list(play_parser.chunks())
        assert chunks[0].prev_urn is None
        assert chunks[0].next_urn == f"{PLAY_BASE}:1.1"
        assert chunks[1].prev_urn == f"{PLAY_BASE}:PRO"
        assert chunks[1].next_urn == f"{PLAY_BASE}:EPI"
        assert chunks[2].prev_urn == f"{PLAY_BASE}:1.1"
        assert chunks[2].next_urn is None

    def test_prologues_own_line_citestructure_still_resolves(self, play_parser):
        """Prologue's nested "line" level (like act > scene > line) stays
        usable for direct citation even though it isn't the chunk level."""
        elem = play_parser.resolve(f"{PLAY_BASE}:PRO.1")
        assert elem.text == "prologue line"


class TestFlatLineSiblingIsNotAStructuralBranch:
    """The extremely common card+line / scene+line pattern in this corpus
    (see e.g. tlg0020.tlg001.perseus-grc2.xml) declares a "line"
    citeStructure as a *root-level sibling* of the chunked branch, purely
    to offer an alternate fine-grained citation path (resolve/generate),
    not a structural division of the work. It must stay resolvable but
    must not be walked as its own toc()/chunks() branch -- unlike an
    actual div-type sibling (prologue/induction/etc., see
    TestSiblingCiteStructures), it would otherwise flood both with one
    entry per line."""

    def test_chunks_do_not_include_line_level(self, drama_parser):
        chunks = list(drama_parser.chunks())
        assert [c.unit for c in chunks] == ["scene", "scene"]

    def test_toc_does_not_include_line_level(self, drama_parser):
        toc = drama_parser.toc()
        assert [e["subtype"] for e in toc] == ["scene", "scene"]

    def test_line_level_still_resolves_directly(self, drama_parser):
        elem = drama_parser.resolve(f"{DRAMA_BASE}:3")
        assert elem.text == "line three"


# --- computed @use: a citation value that is not a plain attribute ----------

TLN_BASE = "urn:cts:engLit:shakespeare.lr.f1"

# The shape of a ShakeDraCor play: the Folger Through-Line-Number lives only
# in @xml:id ("ftln-0034"), on <l> for verse and on <lb> for prose.
TLN_XML = f"""\
    <?xml version="1.0" encoding="UTF-8"?>
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <teiHeader>
        <encodingDesc>
          <refsDecl xml:id="CTS-tln">
            <citeStructure match="/TEI/text/body" use="@xml:base">
              <citeStructure unit="line" delim=":"
                  match=".//l[starts-with(@xml:id, 'ftln-')] | .//lb[starts-with(@xml:id, 'ftln-')]"
                  use="string(number(substring-after(@xml:id, 'ftln-')))"/>
            </citeStructure>
          </refsDecl>
        </encodingDesc>
      </teiHeader>
      <text>
        <body xml:base="{TLN_BASE}">
          <div type="act" n="1"><div type="scene" n="1">
            <sp><p><lb xml:id="ftln-0001" n="1"/>I thought the king had more
              <lb xml:id="ftln-0002" n="2"/>affected the Duke of Albany.</p></sp>
            <sp><l xml:id="ftln-0034" n="34">Attend the lords of France and Burgundy,</l></sp>
          </div></div>
        </body>
      </text>
    </TEI>
"""


@pytest.fixture
def tln_parser(tmp_path):
    return ReferenceParser(LenientTEIDocument(write_xml(tmp_path, TLN_XML)), refsDecl_id="CTS-tln")


class TestComputedUse:
    def test_resolves_a_verse_line_by_its_tln(self, tln_parser):
        el = tln_parser.resolve(f"{TLN_BASE}:34")
        assert el.tag == f"{{{TEI_NS}}}l" and el.get("n") == "34"

    def test_resolves_a_prose_line_by_its_tln(self, tln_parser):
        el = tln_parser.resolve(f"{TLN_BASE}:2")
        assert el.tag == f"{{{TEI_NS}}}lb"

    def test_leading_zeros_are_not_part_of_the_value(self, tln_parser):
        with pytest.raises(CitationError):
            tln_parser.resolve(f"{TLN_BASE}:0034")

    def test_generates_the_tln_urn(self, tln_parser):
        el = tln_parser.resolve(f"{TLN_BASE}:34")
        assert tln_parser.generate(el) == f"{TLN_BASE}:34"

    def test_citations_carry_computed_values(self, tln_parser):
        assert list(tln_parser.citations()) == [f"{TLN_BASE}:1", f"{TLN_BASE}:2", f"{TLN_BASE}:34"]

    def test_plain_attribute_with_a_namespace_prefix(self, tmp_path):
        xml = TLN_XML.replace("use=\"string(number(substring-after(@xml:id, 'ftln-')))\"", 'use="@xml:id"')
        parser = ReferenceParser(LenientTEIDocument(write_xml(tmp_path, xml)), refsDecl_id="CTS-tln")
        assert parser.resolve(f"{TLN_BASE}:ftln-0034").get("n") == "34"


GLOBE_BASE = "urn:cts:engLit:shakespeare.h5.globe"

# The shape of a regenerated Globe play: a line is a point, the milestone at
# its start; an act-level prologue has lines but no scene.
GLOBE_XML = f"""\
    <?xml version="1.0" encoding="UTF-8"?>
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <teiHeader>
        <encodingDesc>
          <refsDecl xml:id="CTS">
            <citeStructure match="/TEI/text/body" use="@xml:base">
              <citeStructure unit="act" delim=":" match="div[@type='act'][@n != 'cast']" use="@n">
                <citeStructure unit="scene" delim="." match="div[@type='scene']" use="@n" n="chunk">
                  <citeStructure unit="line" delim="." match=".//milestone[@unit='line'][@ed='Globe']" use="@n"/>
                </citeStructure>
                <citeStructure unit="line" delim="." match="sp//milestone[@unit='line'][@ed='Globe']" use="@n"/>
              </citeStructure>
            </citeStructure>
          </refsDecl>
        </encodingDesc>
      </teiHeader>
      <text>
        <body xml:base="{GLOBE_BASE}">
          <div type="act" n="cast"><castList/></div>
          <div type="act" n="prologue">
            <sp><l><milestone unit="line" ed="Globe" n="1"/>O for a Muse of fire,</l></sp>
          </div>
          <div type="act" n="1"><div type="scene" n="1">
            <sp><l><milestone unit="line" ed="Globe" n="1"/>My lord, I'll tell you;</l></sp>
          </div></div>
        </body>
      </text>
    </TEI>
"""


@pytest.fixture
def globe_parser(tmp_path):
    return ReferenceParser(LenientTEIDocument(write_xml(tmp_path, GLOBE_XML)))


class TestMilestoneLines:
    def test_a_scene_line_resolves_to_its_milestone(self, globe_parser):
        assert "My lord" in globe_parser.resolve(f"{GLOBE_BASE}:1.1.1").tail

    def test_an_act_level_line_resolves_without_a_scene(self, globe_parser):
        assert "Muse of fire" in globe_parser.resolve(f"{GLOBE_BASE}:prologue.1").tail

    def test_citations_exclude_the_cast_list_and_do_not_double_count(self, globe_parser):
        assert list(globe_parser.citations()) == [
            f"{GLOBE_BASE}:prologue", f"{GLOBE_BASE}:prologue.1",
            f"{GLOBE_BASE}:1", f"{GLOBE_BASE}:1.1", f"{GLOBE_BASE}:1.1.1",
        ]


class TestComputedUseResultTypes:
    def _parser(self, tmp_path, use):
        xml = TLN_XML.replace("string(number(substring-after(@xml:id, 'ftln-')))", use)
        assert xml != TLN_XML
        return ReferenceParser(LenientTEIDocument(write_xml(tmp_path, xml)), refsDecl_id="CTS-tln")

    def test_numeric_result_has_no_trailing_zero(self, tmp_path):
        parser = self._parser(tmp_path, "number(substring-after(@xml:id, 'ftln-'))")
        assert list(parser.citations()) == [f"{TLN_BASE}:1", f"{TLN_BASE}:2", f"{TLN_BASE}:34"]
        assert parser.resolve(f"{TLN_BASE}:34").get("n") == "34"

    def test_expression_starting_with_an_attribute_is_still_xpath(self, tmp_path):
        parser = self._parser(tmp_path, "@missing | @n")
        assert list(parser.citations()) == [f"{TLN_BASE}:1", f"{TLN_BASE}:2", f"{TLN_BASE}:34"]


def test_milestone_chunk_urns_carry_computed_use(tmp_path):
    xml = f"""\
    <?xml version="1.0" encoding="UTF-8"?>
    <TEI xmlns="http://www.tei-c.org/ns/1.0">
      <teiHeader><encodingDesc><refsDecl xml:id="CTS">
        <citeStructure match="/TEI/text/body" use="@xml:base">
          <citeStructure unit="card" delim=":" match=".//milestone[@unit='card']"
              use="concat('c', @n)" n="chunk"/>
        </citeStructure>
      </refsDecl></encodingDesc></teiHeader>
      <text><body xml:base="{TLN_BASE}">
        <p><milestone unit="card" n="1"/>one</p>
        <p><milestone unit="card" n="2"/>two</p>
      </body></text>
    </TEI>
"""
    parser = ReferenceParser(LenientTEIDocument(write_xml(tmp_path, xml)))
    assert [c.cts_urn for c in parser.chunks()] == [f"{TLN_BASE}:c1", f"{TLN_BASE}:c2"]
