"""Centralized image upload/delete service backed by Cloudinary."""

from __future__ import annotations

import logging
import os
import uuid
from urllib.parse import urlparse

import cloudinary
import cloudinary.uploader

logger = logging.getLogger(__name__)

_configured = False
_LEGACY_ROOT = "smartmenu"
# Folders next to the restaurant folders that hold many owners' images. A restaurant
# with one of these slugs must not get delete rights over them.
SHARED_FOLDERS = frozenset({"drafts", "onboarding"})


def folder_root() -> str:
    """Per-environment Cloudinary root folder: ``smartmenu-dev`` when
    ENVIRONMENT is ``dev``/``development``, otherwise ``smartmenu-prod``. Keeps dev and prod
    uploads apart in a shared Cloudinary account."""
    from core.config import normalize_environment

    env = normalize_environment(os.getenv("ENVIRONMENT"))
    return f"{_LEGACY_ROOT}-{'dev' if env == 'development' else 'prod'}"


def restaurant_folder(slug: str) -> str:
    return f"{folder_root()}/{slug.lower()}"


def onboarding_folder() -> str:
    return f"{folder_root()}/onboarding"


def draft_folder(draft_id: str) -> str:
    return f"{folder_root()}/drafts/{draft_id}"


def url_in_restaurant_scope(url: str, slug: str) -> bool:
    """True if the image that ``delete_image`` would destroy for this URL lives in
    this restaurant's folder, in the current environment root or the legacy
    ``smartmenu/`` root (images uploaded before the per-environment split).

    Checks the public_id itself, never the raw URL: the folder name can appear in
    a query string while the path points at another restaurant's image."""
    slug = slug.lower()
    if slug in SHARED_FOLDERS:
        return False
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.netloc != "res.cloudinary.com":
        return False
    public_id = _extract_public_id(url)
    if not public_id:
        return False
    return public_id.startswith(
        tuple(f"{root}/{slug}/" for root in (folder_root(), _LEGACY_ROOT))
    )


def _ensure_configured() -> None:
    global _configured
    if _configured:
        return

    cloud_name = os.getenv("CLOUDINARY_CLOUD_NAME")
    api_key = os.getenv("CLOUDINARY_API_KEY")
    api_secret = os.getenv("CLOUDINARY_API_SECRET")

    if not all([cloud_name, api_key, api_secret]):
        raise RuntimeError(
            "Missing Cloudinary configuration. "
            "Set CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, and CLOUDINARY_API_SECRET."
        )

    cloudinary.config(
        cloud_name=cloud_name,
        api_key=api_key,
        api_secret=api_secret,
        secure=True,
    )
    _configured = True


def upload_image(
    file_bytes: bytes,
    *,
    folder: str,
    content_type: str = "image/jpeg",
) -> str:
    """Upload image bytes to Cloudinary and return the public HTTPS URL.

    Args:
        file_bytes: Raw image bytes.
        folder: Logical folder path (e.g. ``smartmenu-prod/my-restaurant``).
        content_type: MIME type hint for Cloudinary.

    Returns:
        The ``secure_url`` string from Cloudinary.
    """
    _ensure_configured()

    # public_id path is used in delivery URLs and owner delete scoping.
    # asset_folder places the asset in the Media Library tree (dynamic folder mode).
    public_id = f"{folder}/{uuid.uuid4()}"

    result = cloudinary.uploader.upload(
        file_bytes,
        public_id=public_id,
        asset_folder=folder,
        resource_type="image",
        overwrite=False,
    )

    url = result.get("secure_url")
    if not url:
        raise RuntimeError("Cloudinary upload succeeded but returned no secure_url.")

    logger.info("Image uploaded: %s", url)
    return str(url)


def delete_image(public_url: str) -> bool:
    """Delete an image from Cloudinary by its public URL.

    Extracts the ``public_id`` from the URL path and calls destroy.

    Returns:
        True if Cloudinary acknowledged the deletion, False otherwise.
    """
    _ensure_configured()

    public_id = _extract_public_id(public_url)
    if not public_id:
        logger.warning("Could not extract public_id from URL: %s", public_url)
        return False

    result = cloudinary.uploader.destroy(public_id, resource_type="image")
    ok = result.get("result") == "ok"
    if ok:
        logger.info("Image deleted: %s", public_id)
    else:
        logger.warning("Cloudinary destroy returned: %s for %s", result, public_id)
    return ok


def _extract_public_id(url: str) -> str | None:
    """Extract the Cloudinary public_id from a secure_url.

    Cloudinary URLs follow the pattern:
        https://res.cloudinary.com/{cloud}/image/upload/v{version}/{public_id}.{ext}

    We need to strip the version prefix and file extension.
    """
    parsed = urlparse(url)
    path = parsed.path  # e.g. /image/upload/v1234567890/smartmenu/slug/abc.jpg

    upload_marker = "/image/upload/"
    idx = path.find(upload_marker)
    if idx == -1:
        return None

    after_upload = path[idx + len(upload_marker) :]

    # Strip version prefix (v1234567890/)
    if after_upload.startswith("v") and "/" in after_upload:
        first_slash = after_upload.index("/")
        version_candidate = after_upload[1:first_slash]
        if version_candidate.isdigit():
            after_upload = after_upload[first_slash + 1 :]

    # Strip file extension
    dot_idx = after_upload.rfind(".")
    if dot_idx != -1:
        after_upload = after_upload[:dot_idx]

    return after_upload or None
