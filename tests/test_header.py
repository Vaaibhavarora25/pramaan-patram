import pytest
from pramaan.evidence import plausible_number, answer_fields
from pramaan.models import ExtractedInvoice

@pytest.mark.parametrize("ref", ["000/000", "XXX-3021", "****22", None, "###910"])
def test_unusable_header(ref):
    page = ExtractedInvoice(invoice_no=ref, invoice_date="2026-03-12")
    fields = answer_fields(page, page, [], False)
    assert fields["invoice_no"] != "ACCEPT"
    assert fields["invoice_date"] != "ACCEPT"

@pytest.mark.parametrize("ref", ["A/10/24", "LX-321", "00102"])
def test_reference(ref):
    assert plausible_number(ref)
