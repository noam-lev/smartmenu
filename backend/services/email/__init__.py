"""Transactional email: one branded layout, copy in every supported language."""

from services.email.templates import Email, build_email, resolve_locale

__all__ = ["Email", "build_email", "resolve_locale"]
