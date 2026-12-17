from scripts.update_sec_candidates import (
    extract_text,
    get_submission_document,
    is_convertible_preferred_announcement,
    normalize_accession,
    related_prospectuses,
)


def test_normalize_accession_removes_dashes_and_whitespace():
    assert normalize_accession(" 0001193125-26-123456 ") == "000119312526123456"


def test_extract_text_omits_script_and_style_content():
    text = extract_text(
        "<html><style>hidden css</style><body>Certificate "
        "<b>of Designations</b><script>hidden js</script></body></html>"
    )

    assert "Certificate of Designations" in text
    assert "hidden css" not in text
    assert "hidden js" not in text


def test_announcement_filter_requires_structural_terms():
    assert is_convertible_preferred_announcement(
        "Certificate of Designations for mandatory convertible preferred stock"
    )
    assert is_convertible_preferred_announcement(
        "Certificate of Designations of preferred stock with mandatory conversion"
    )
    assert not is_convertible_preferred_announcement(
        "Certificate of Designations for preferred stock"
    )
    assert not is_convertible_preferred_announcement(
        "Certificate of Designations for mandatory convertible notes"
    )


def test_get_submission_document_matches_accession_without_dashes():
    submissions = {
        "accessionNumber": ["0001193125-26-123456", "0001193125-26-654321"],
        "primaryDocument": ["offering.htm", "amendment.htm"],
    }

    assert get_submission_document(submissions, "000119312526654321") == "amendment.htm"
    assert get_submission_document(submissions, "not-found") == ""


def test_related_prospectuses_only_keeps_supported_forms_in_date_window():
    submissions = {
        "form": ["424B5", "424B2", "8-K", "424B3", "424B5"],
        "filingDate": [
            "2026-03-10",
            "2026-03-20",
            "2026-03-10",
            "2026-03-01",
            "invalid",
        ],
        "accessionNumber": [
            "0001193125-26-000001",
            "0001193125-26-000002",
            "0001193125-26-000003",
            "0001193125-26-000004",
            "0001193125-26-000005",
        ],
        "primaryDocument": [
            "final.htm",
            "late.htm",
            "announcement.htm",
            "early.htm",
            "invalid.htm",
        ],
    }

    result = related_prospectuses("12345", "2026-03-10", submissions)

    assert [filing["form"] for filing in result] == ["424B5", "424B2", "424B3"]
    assert result[0]["accession"] == "000119312526000001"
    assert result[0]["url"].endswith("/12345/000119312526000001/final.htm")
    assert result[1]["url"].endswith("/12345/000119312526000002/late.htm")
    assert result[2]["url"].endswith("/12345/000119312526000004/early.htm")
