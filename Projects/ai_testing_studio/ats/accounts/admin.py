"""Who is an administrator.

An administrator can see every user, add credits and delete users, so the check is strict:

* the email must be on the admin list: the fingerprints below (SHA-256 of the lower-case address, so the address itself is not published in
  the repository) or the ``ADMIN_EMAILS`` secret (comma separated), and
* the account must be linked to a Google or GitHub identity. Those providers confirm the person owns the email; a password account does not,
  because the studio does not verify email addresses at sign-up, so anybody could register somebody else's address.

For the same reason an admin email cannot be used with a password (neither to sign up nor to log in), and when an admin signs in with Google
or GitHub for the first time, any password and any older login of that account are removed.
"""

from __future__ import annotations

import hashlib
from typing import Any

from ats.accounts import store
from ats.config import _secret

ADMIN_EMAIL_HASHES = frozenset({
    "8a2f06c7fc2d72c54ea1cee4735e780a1406d273fabb19eee62c470ff5dab2ec",
})  # fmt: skip


def _clean(email: Any) -> str:
    return str(email or "").strip().lower()


def is_admin_email(email: Any) -> bool:
    address = _clean(email)
    if not address:
        return False
    if hashlib.sha256(address.encode("utf-8")).hexdigest() in ADMIN_EMAIL_HASHES:
        return True
    listed = {_clean(item) for item in (_secret("ADMIN_EMAILS") or "").split(",")}
    return address in listed


def is_admin(user: dict[str, Any] | None) -> bool:
    """True for a signed-in administrator. Checked on the server by every admin action, not only when the menu is drawn."""
    if not user or not is_admin_email(user.get("email")):
        return False
    if (_secret("ADMIN_REQUIRE_PROVIDER") or "true").strip().lower() == "false":  # tests and private installations
        return True
    return store.has_identity(str(user.get("id", "")))
