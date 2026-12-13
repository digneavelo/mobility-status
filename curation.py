"""
Curation watchdog.

Fetches every photo from Panoramax for the configured users and compares
the photo IDs with curated.json:
- opens a GitHub issue (label "curation") for each photo not yet curated,
  with links to the photo on Panoramax and its location on OpenStreetMap;
- closes the issue once the photo ID appears under "photos" in curated.json
  or is listed in its "ignored" array.

Designed to run inside the GitHub Actions workflow (uses the `gh` CLI).
"""

import json
import os
import subprocess
import sys

from panoramax_export import USER_UUIDS, get_sequence_photos, get_user_sequences

LABEL = "curation"
REPO = os.environ.get("GITHUB_REPOSITORY", "digneavelo/mobility-status")
CURATED_FILE = "curated.json"


def gh(*args, check=True):
    result = subprocess.run(
        ["gh", *args, "--repo", REPO],
        capture_output=True,
        text=True,
        check=check,
    )
    return result.stdout


def load_curated_file(path):
    """Returns (curated_ids, ignored_ids) from curated.json."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return set(), set()
    curated = set(data.get("photos", {}).keys())
    ignored = set(data.get("ignored", []))
    return curated, ignored


def fetch_all_photos():
    """Returns {photo_id: (lon, lat)} for every photo of the configured users."""
    photos = {}
    for user_uuid in USER_UUIDS:
        for seq in get_user_sequences(user_uuid):
            for feature in get_sequence_photos(seq["url"]):
                coords = feature.get("geometry", {}).get("coordinates", [None, None])
                photos[feature["id"]] = (coords[0], coords[1])
    return photos


def ensure_label():
    try:
        gh("label", "create", LABEL, "--color", "FBCA04",
           "--description", "Photo waiting to be curated in curated.json")
    except subprocess.CalledProcessError:
        pass  # label already exists


def get_tracked_issues():
    """Returns {photo_id: issue_number} for open issues labeled 'curation'."""
    try:
        output = gh("issue", "list", "--state", "open", "--label", LABEL,
                    "--json", "number,body", "--limit", "500")
    except subprocess.CalledProcessError:
        return {}

    tracked = {}
    for issue in json.loads(output):
        for line in issue["body"].splitlines():
            # Tolerate markdown formatting, e.g. "**Photo ID:** <id>"
            clean = line.strip().replace("**", "")
            if clean.startswith("Photo ID: "):
                tracked[clean.split("Photo ID: ", 1)[1].strip()] = issue["number"]
    return tracked


def create_issue(pic_id, lon, lat):
    title = f"[Curation] New photo to classify ({pic_id[:8]})"
    body = f"""A new photo was uploaded to Panoramax and is not yet in `curated.json`.

**Photo ID:** {pic_id}
**Photo:** https://panoramax.openstreetmap.fr/#pic={pic_id}
**Location:** https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=17/{lat}/{lon}

To curate it, add an entry for this ID under `photos` in
[curated.json](https://github.com/{REPO}/blob/main/curated.json)
with a `color`, a `category` (and optionally a `title`), then commit.
If the photo should be skipped instead, add its ID to the `ignored` list.
Either way, this issue will be closed automatically on the next workflow run.
"""
    gh("issue", "create", "--title", title, "--label", LABEL, "--body", body)
    print(f"  Issue created for {pic_id}: {title}")


def close_issue(pic_id, issue_number, ignored=False):
    reason = ("has been added to the `ignored` list"
              if ignored else "has been curated in `curated.json`")
    gh("issue", "close", str(issue_number),
       "--comment", f"Photo `{pic_id}` {reason}. Closing.")
    print(f"  Issue #{issue_number} closed for {pic_id}")


def main():
    ensure_label()
    curated, ignored = load_curated_file(CURATED_FILE)
    handled = curated | ignored
    photos = fetch_all_photos()
    tracked = get_tracked_issues()
    print(f"{len(photos)} photos on Panoramax, "
          f"{len(curated)} curated, {len(ignored)} ignored, "
          f"{len(tracked)} open curation issues")

    created, closed = 0, 0
    for pic_id, (lon, lat) in photos.items():
        issue_number = tracked.pop(pic_id, None)  # None if no open issue yet

        if pic_id not in handled:
            if issue_number is None:
                create_issue(pic_id, lon, lat)
                created += 1
        elif issue_number is not None:
            close_issue(pic_id, issue_number, ignored=pic_id in ignored)
            closed += 1

    # Close issues whose photo no longer exists on Panoramax
    for pic_id, issue_number in tracked.items():
        close_issue(pic_id, issue_number)
        closed += 1

    print(f"\nCuration check done: {created} issue(s) created, {closed} closed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
