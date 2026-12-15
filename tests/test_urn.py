from __future__ import annotations

import warnings

import pytest

from perseus_cts import (
    Chunker,
    CitationError,
    CTSResolver,
    LenientTEIDocument,
    is_doubled,
    passage_components,
    passage_of,
    split_passage,
    version_urn_of,
)
from perseus_cts.commentary import _parse_link_target

ILIAD = "urn:cts:greekLit:tlg0012.tlg001.perseus-grc2"
HEROIDES = "urn:cts:latinLit:phi0959.phi002.perseus-eng2"


class TestSplitPassage:
    def test_dotted_passage(self):
        assert split_passage(f"{ILIAD}:2.35") == (ILIAD, "2.35")

    def test_colon_passage_keeps_every_component(self):
        assert split_passage(f"{ILIAD}:2:35") == (ILIAD, "2:35")
        assert passage_of(f"{ILIAD}:2:35") == "2:35"
        assert version_urn_of(f"{ILIAD}:2:35") == ILIAD

    def test_mixed_delimiters(self):
        assert passage_of(f"{ILIAD}:2:35.4") == "2:35.4"

    def test_no_passage(self):
        assert split_passage(ILIAD) == (ILIAD, "")

    def test_passage_components(self):
        assert passage_components("2:35.4") == ["2", "35", "4"]
        assert passage_components("94") == ["94"]


def test_is_doubled():
    assert is_doubled(f"{ILIAD}:{ILIAD}")
    assert is_doubled(f"{ILIAD}:{ILIAD}.1")
    assert not is_doubled(f"{ILIAD}:2:35")
    assert not is_doubled(ILIAD)


def test_commentary_link_target_with_colon_passage():
    assert _parse_link_target(f"{ILIAD}:2:35 #c1") == (ILIAD, "2:35", "c1")


def _doc(tmp_path, base: str, cite_structure: str, body: str) -> LenientTEIDocument:
    path = tmp_path / "doc.xml"
    path.write_text(
        f"""<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><encodingDesc>
        <refsDecl xml:id="CTS"><citeStructure match="/TEI/text/body" use="@xml:base">
        {cite_structure}</citeStructure></refsDecl></encodingDesc></teiHeader>
        <text><body xml:base="{base}">{body}</body></text></TEI>"""
    )
    return LenientTEIDocument(path)


# As in phi0959.phi002.perseus-eng2, down to the card level's missing @delim.
@pytest.fixture
def colon_doc(tmp_path):
    return _doc(
        tmp_path,
        HEROIDES,
        """<citeStructure unit="poem" delim=":" use="@n" match="div/div[@subtype='poem']">
             <citeStructure unit="card" use="@n" match="div[@subtype='card']" n="chunk"/>
           </citeStructure>""",
        """<div type="translation">
             <div n="1" subtype="poem"><div n="1" subtype="card"><p>a</p></div></div>
             <div n="2" subtype="poem"><div n="1" subtype="card"><p>b</p></div></div>
           </div>""",
    )


class TestColonPassages:
    def test_chunks_have_the_version_as_base_urn(self, colon_doc):
        chunks = Chunker(colon_doc).citation_chunks
        assert [c.cts_urn for c in chunks] == [f"{HEROIDES}:1:1", f"{HEROIDES}:2:1"]
        assert {c.base_urn for c in chunks} == {HEROIDES}

    def test_resolve_round_trips_chunk_urns(self, colon_doc):
        resolver = CTSResolver(colon_doc)
        for urn, text in ((f"{HEROIDES}:1:1", "a"), (f"{HEROIDES}:2:1", "b")):
            assert "".join(resolver.resolve(urn).itertext()).strip() == text

    def test_resolve_without_passage_raises(self, colon_doc):
        with pytest.raises(CitationError):
            CTSResolver(colon_doc).resolve(HEROIDES)


BODY = f"""<div type="edition" n="{ILIAD}"><div subtype="book" n="1"><p>a</p></div>
           <div subtype="book" n="2"><p>b</p></div></div>"""


def test_citing_the_edition_div_warns_once(tmp_path):
    doc = _doc(
        tmp_path,
        ILIAD,
        """<citeStructure unit="edition" delim=":" match="div[@type='edition']" use="@n">
             <citeStructure unit="book" delim="." match="div[@subtype='book']" use="@n"/>
           </citeStructure>""",
        BODY,
    )
    with pytest.warns(UserWarning, match="doubled") as caught:
        chunks = Chunker(doc).citation_chunks
    assert len(caught) == 1
    assert all(is_doubled(c.cts_urn) for c in chunks)


def test_matching_through_the_edition_div_does_not_warn(tmp_path):
    doc = _doc(
        tmp_path,
        ILIAD,
        """<citeStructure unit="book" delim=":" match="div/div[@subtype='book']" use="@n"/>""",
        BODY,
    )
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        chunks = Chunker(doc).citation_chunks
    assert [c.cts_urn for c in chunks] == [f"{ILIAD}:1", f"{ILIAD}:2"]
