"""
Validation test for curated.json.

Checks that the committed curated.json is correctly filled:
- has a "photos" object and an "ignored" array;
- every entry under "photos" has a non-empty "color", "category" and "title";
- "color" and "category" use the allowed values;
- every ID in "ignored" is a non-empty string and not also in "photos".

Run with: python test_curated.py
Exits 0 on success, 1 with a list of problems otherwise.
"""

import json
import sys

CURATED_FILE = "curated.json"

VALID_COLORS = {"green", "yellow", "orange", "red", "purple", "pink"}
VALID_CATEGORIES = {"infrastructure", "security", "signs", "parking"}
REQUIRED_FIELDS = ("color", "category", "title")


def validate(path=CURATED_FILE):
    """Returns a list of error messages (empty if the file is valid)."""
    errors = []

    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return [f"{path}: file not found"]
    except json.JSONDecodeError as e:
        return [f"{path}: invalid JSON: {e}"]

    if not isinstance(data, dict):
        return [f"{path}: top level must be an object"]

    photos = data.get("photos")
    if not isinstance(photos, dict):
        errors.append(f'{path}: "photos" must be an object')
        photos = {}

    ignored = data.get("ignored", [])
    if not isinstance(ignored, list):
        errors.append(f'{path}: "ignored" must be an array')
        ignored = []

    for pic_id, entry in photos.items():
        if not isinstance(entry, dict):
            errors.append(f'{path}: photos."{pic_id}" must be an object')
            continue
        for field in REQUIRED_FIELDS:
            value = entry.get(field)
            if not isinstance(value, str) or not value.strip():
                errors.append(f'{path}: photos."{pic_id}".{field} is missing or empty')
        color = entry.get("color")
        if isinstance(color, str) and color.strip() and color not in VALID_COLORS:
            errors.append(
                f'{path}: photos."{pic_id}".color {color!r} is not one of '
                f"{sorted(VALID_COLORS)}"
            )
        category = entry.get("category")
        if (isinstance(category, str) and category.strip()
                and category not in VALID_CATEGORIES):
            errors.append(
                f'{path}: photos."{pic_id}".category {category!r} is not one of '
                f"{sorted(VALID_CATEGORIES)}"
            )

    ignored_set = set()
    for pic_id in ignored:
        if not isinstance(pic_id, str) or not pic_id.strip():
            errors.append(f'{path}: "ignored" contains a non-string or empty ID')
            continue
        if pic_id in photos:
            errors.append(
                f'{path}: "{pic_id}" is both in "photos" and "ignored"')
        ignored_set.add(pic_id)

    return errors


def main():
    errors = validate()
    if errors:
        print(f"curated.json validation FAILED ({len(errors)} problem(s)):")
        for e in errors:
            print(f"  - {e}")
        return 1
    with open(CURATED_FILE, encoding="utf-8") as f:
        data = json.load(f)
    print(f"curated.json OK: {len(data['photos'])} curated photos, "
          f"{len(data.get('ignored', []))} ignored")
    return 0


if __name__ == "__main__":
    sys.exit(main())
