"""When two identities are the same one: the same address and the same name.

Only spelling is evened out (Unicode form, case, spacing). Whether two different names
belong to one human being is a question for a person, see ``person_change``.
"""

import unicodedata

Identity = tuple[str | None, str | None]  # address, name


def normal_name(name: str | None) -> str:
    return " ".join(unicodedata.normalize("NFKC", name or "").casefold().split())


def same_address(a: str | None, b: str | None) -> bool:
    return (a or "").strip().lower() == (b or "").strip().lower()


def same_identity(before: Identity, after: Identity) -> bool:
    """Whether ``after`` still is ``before``. Learning a missing address or name is no
    change; losing the address is one."""
    if before[0] and not same_address(before[0], after[0]):
        return False
    old, new = normal_name(before[1]), normal_name(after[1])
    return not (old and new) or old == new
