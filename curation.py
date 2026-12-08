"""
Curation watchdog.

Compares the photos in data.geojson with annotations.json:
- opens a GitHub issue (label "curation") for each photo missing
  a color or a category;
- automatically closes the issue once the photo is annotated.

Designed to run inside the GitHub Actions workflow (uses the `gh` CLI).
"""

import json
import os
import subprocess
import sys

LABEL = "curation"
REPO = os.environ.get("GITHUB_REPOSITORY", "digneavelo/mobility-status")
ANNOTATIONS_FILE = "annotations.json"
DATA_FILE = "data.geojson"


def gh(*args, check=True):
    result = subprocess.run(
        ["gh", *args, "--repo", REPO],
        capture_output=True,
        text=True,
        check=check,
    )
    return result.stdout


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def needs_curation(pic_id, annotations):
    """A photo needs curation if color or category is missing."""
    ann = annotations.get(pic_id, {})
    return ann.get("color") is None or ann.get("category") is None


def get_tracked_issues():
    """Returns {photo_id: issue_number} for open issues labeled 'curation'."""
    try:
        gh("label", "create", LABEL, "--color", "FBCA04",
           "--description", "Photo waiting for color/category annotation")
    except subprocess.CalledProcessError:
        pass  # label already exists

    try:
        output = gh("issue", "list", "--state", "open", "--label", LABEL,
                    "--json", "number,body", "--limit", "500")
    except subprocess.CalledProcessError:
        return {}

    tracked = {}
    for issue in json.loads(output):
        for line in issue["body"].splitlines():
            if line.startswith("Photo ID: "):
                tracked[line.split("Photo ID: ", 1)[1].strip()] = issue["number"]
    return tracked


def create_issue(props, lon, lat):
    pic_id = props["id"]
    title = f"[Curation] {props['sequence_title']} ({pic_id[:8]})"
    body = f"""This photo needs to be curated: `color` and/or `category` is missing in `annotations.json`.

**Photo ID:** {pic_id}
**Sequence title:** {props['sequence_title']}
**Location:** https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=17/{lat}/{lon}
**Photo:** https://panoramax.openstreetmap.fr/#pic={pic_id}

To curate it, fill in `color` and `category` for this ID in
[annotations.json](https://github.com/{REPO}/blob/main/annotations.json)
and commit. This issue will be closed automatically on the next workflow run.
"""
    gh("issue", "create", "--title", title, "--label", LABEL,
       "--body", body)
    print(f"  🐛 Issue created for {pic_id}: {title}")


def close_issue(pic_id, issue_number):
    gh("issue", "close", str(issue_number),
       "--comment", f"Photo `{pic_id}` is now annotated. Closing.")
    print(f"  ✅ Issue #{issue_number} closed for {pic_id}")


def main():
    data = load_json(DATA_FILE)
    annotations = load_json(ANNOTATIONS_FILE)

    known_ids = {f["properties"]["id"] for f in data["features"]}
    tracked = get_tracked_issues()
    print(f"📋 {len(tracked)} open curation issues")

    created, closed = 0, 0
    for feature in data["features"]:
        props = feature["properties"]
        pic_id = props["id"]
        tracked_id = tracked.pop(pic_id, None)  # None if no issue yet

        if needs_curation(pic_id, annotations):
            if tracked_id is None:
                create_issue(props, *feature["geometry"]["coordinates"])
                created += 1
        elif tracked_id is not None:
            close_issue(pic_id, tracked_id)
            closed += 1

    # Close issues whose photo no longer exists (e.g. deleted from Panoramax)
    for pic_id, issue_number in tracked.items():
        if pic_id not in known_ids:
            close_issue(pic_id, issue_number)
            closed += 1

    print(f"\n✅ Curation check done: {created} issue(s) created, {closed} closed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
