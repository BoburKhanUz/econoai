"""Live Crossref DOI lookup (marker `live`): DOIs with ':' are encoded correctly and the record parses."""

import asyncio

import pytest

from app.connectors.crossref import CrossrefConnector
from app.references.crossref import lookup_doi
from app.references.styles import format_apa

pytestmark = pytest.mark.live


@pytest.mark.parametrize(
    ("doi", "expected_type"),
    [("10.1016/j.worlddev.2010.10.006", "article"), ("10.1093/acprof:oso/9780198736912.003.0030", "chapter")],
)
def test_lookup_doi_live(doi, expected_type):
    conn = CrossrefConnector(user_agent="EconoAI/0.1 (research prototype)")
    hit = asyncio.run(lookup_doi(conn, doi))
    assert hit.reference.type == expected_type
    assert hit.reference.doi == doi
    assert hit.provenance["source"] == "crossref" and not hit.provenance["is_sample"]
    assert format_apa(hit.reference).text.endswith(f"https://doi.org/{doi}")
