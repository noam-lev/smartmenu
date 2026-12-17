from db.stores.onboarding import slug_problem


def test_landing_language_routes_are_reserved_slugs() -> None:
    # Two-letter slugs are already too short; the longer ones must be reserved explicitly.
    for slug in ("en", "he", "sitemap", "robots", "llms"):
        assert slug_problem(slug) is not None, slug
    for slug in ("sitemap", "robots", "llms"):
        assert slug_problem(slug) == "reserved", slug
