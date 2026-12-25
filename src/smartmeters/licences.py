"""Fail if an installed package has a licence that is not on the list of ones that sit well with MIT.

    python -m smartmeters.licences

Run in the image, it covers exactly what the lock file installs.
"""

import re
from importlib.metadata import distributions

# Permissive licences, and MPL, which asks only that changes to its own files are shared.
ALLOWED = re.compile(r"\b(MIT|MIT-CMU|0?BSD|Apache|MPL|Mozilla|PSF|ISC|Zlib|CC0|HPND)\b", re.IGNORECASE)


def stated_licence(metadata) -> str:
    """The licence a package declares: its expression, else its classifiers, else its licence line."""
    if metadata.get("License-Expression"):
        return metadata["License-Expression"]
    classes = [
        c.split("::")[-1].strip() for c in metadata.get_all("Classifier") or [] if c.startswith("License ::")
    ]
    lines = (metadata.get("License") or "").strip().splitlines()
    return " OR ".join(classes) or (lines[0] if lines else "")


def allowed(licence: str) -> bool:
    """Every "AND" part needs an "OR" alternative that is on the list and is not GPL.

    Splitting on AND first errs on the strict side when an expression with brackets mixes the two.
    """
    return all(
        any(ALLOWED.search(choice) and "GPL" not in choice.upper() for choice in part.split(" OR "))
        for part in licence.split(" AND ")
    )


def main() -> None:
    found = {d.metadata["Name"]: stated_licence(d.metadata) for d in distributions()}
    bad = {name: licence or "none stated" for name, licence in found.items() if not allowed(licence)}
    for name, licence in sorted(bad.items()):
        print(f"not on the list: {name}: {licence}")
    print(f"{len(found)} packages checked, {len(bad)} not on the list")
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
