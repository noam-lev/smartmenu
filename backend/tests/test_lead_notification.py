from services.lead_notification import _format_lead_email


def test_enterprise_lead_is_tagged_in_subject_and_body():
    subject, text, html = _format_lead_email(
        name="Dana", restaurant="Cafe", email="d@x.co", phone="", locale="en",
        source="enterprise_plan", message="Three branches",
    )
    assert subject.startswith("[Studio (Enterprise) plan]")
    assert "enterprise_plan" in text and "Three branches" in text
    assert "Studio (Enterprise) plan" in html


def test_default_source_is_general():
    subject, _, _ = _format_lead_email(
        name="Dana", restaurant="Cafe", email="d@x.co", phone="", locale="he"
    )
    assert subject.startswith("[פנייה כללית]")
