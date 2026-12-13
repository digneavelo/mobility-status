import json
import os
import sys

import requests

# ─────────────────────────────────────────────
# Configuration
# ─────────────────────────────────────────────
API_BASE = "https://panoramax.openstreetmap.fr/api"

# The user UUIDs are read from the UUID_USERS environment variable
# (exposed from the UUID_USERS repository variable in GitHub Actions).
# Accepted formats: JSON array (["uuid1", "uuid2"]) or comma-separated
# list (uuid1,uuid2).
def load_user_uuids():
    raw = os.environ.get("UUID_USERS", "").strip()
    if not raw:
        sys.exit(
            "UUID_USERS is not set. Set the UUID_USERS repository variable "
            "(Settings > Secrets and variables > Variables) and expose it to "
            "this script, e.g. UUID_USERS: ${{ vars.UUID_USERS }}."
        )
    try:
        uuids = json.loads(raw)
    except json.JSONDecodeError:
        uuids = [u.strip() for u in raw.split(",")]
    if isinstance(uuids, str):
        uuids = [uuids.strip()]
    if not isinstance(uuids, list) or not all(
        isinstance(u, str) and u.strip() for u in uuids
    ):
        sys.exit(f"UUID_USERS must be a JSON array or comma-separated list of UUIDs, got: {raw!r}")
    return [u.strip() for u in uuids]

USER_UUIDS = load_user_uuids()
OUTPUT_GEOJSON = "data.geojson"
ANNOTATIONS_FILE = "curated.json"

VALID_CATEGORIES = {"infrastructure", "security", "signs", "parking"}
VALID_COLORS = {"green", "yellow", "orange", "red", "purple", "pink"}

# The JWT token is read from the PANORAMAX_JWT environment variable
# (public Panoramax data does not require authentication; the token is
#  only needed if your sequences are private).
JWT_TOKEN = os.environ.get("PANORAMAX_JWT", "")
HEADERS = {"Authorization": f"Bearer {JWT_TOKEN}"} if JWT_TOKEN else {}

# ─────────────────────────────────────────────
# Manual annotations per photo
# ─────────────────────────────────────────────
def load_annotations():
    """
    Loads manual annotations from curated.json.
        Expected format:
    {
        "photos": {
            "<photo_id>": {
                "color": "orange",
                "category": "security",
                "title": "Short description of the photo"
            },
            ...
        },
        "ignored": ["<photo_id>", ...]
    }
    Only the "photos" node is used here; "ignored" IDs are skipped.
    Returns an empty dict if the file does not exist.
    """
    if not os.path.exists(ANNOTATIONS_FILE):
        return {}
    with open(ANNOTATIONS_FILE, encoding="utf-8") as f:
        data = json.load(f)

    annotations = {}
    for pic_id, props in data.get("photos", {}).items():
        color = props.get("color")
        category = props.get("category")
        annotations[pic_id] = {
            "color": color if color in VALID_COLORS else None,
            "category": category if category in VALID_CATEGORIES else None,
            "title": props.get("title"),
        }
    return annotations

# ─────────────────────────────────────────────
# Step 1: Fetch the list of sequences
# ─────────────────────────────────────────────
def get_user_sequences(user_uuid):
    """
    Fetches all sequences from /api/users/<uuid>/collection.
    Returns a list of dicts {url, title, user}.
    """
    sequences = []
    url = f"{API_BASE}/users/{user_uuid}/collection?limit=100"

    page = 1
    while url:
        print(f"  📄 Page {page}...")
        resp = requests.get(url, headers=HEADERS)
        resp.raise_for_status()
        data = resp.json()

        for link in data.get("links", []):
            if link.get("rel") == "child":
                sequences.append({
                    "url": link["href"],
                    "user": user_uuid,
                })

        # Pagination
        url = None
        for link in data.get("links", []):
            if link.get("rel") == "next":
                url = link["href"]
                break

        page += 1

    return sequences

# ─────────────────────────────────────────────
# Step 2: Fetch all photos of a sequence
# ─────────────────────────────────────────────
def get_sequence_photos(seq_url):
    """
    Fetches all photos of a sequence with pagination.
    """
    photos = []
    url = seq_url + "/items?limit=1000"

    while url:
        resp = requests.get(url, headers=HEADERS)
        resp.raise_for_status()
        data = resp.json()

        for feature in data.get("features", []):
            photos.append(feature)

        url = None
        for link in data.get("links", []):
            if link.get("rel") == "next":
                url = link["href"]
                break

    return photos

# ─────────────────────────────────────────────
# Step 3: Extract photo information
# ─────────────────────────────────────────────
def extract_photo_feature(feature, user_uuid, annotations):
    """
    Extracts the location, sequence name, photo URL, user UUID and manual
    annotations (color, category) as a GeoJSON Feature.
    Returns None if the photo has no 'color' AND 'category' annotations.
    """
    pic_id = feature["id"]

    # Skip photos without complete annotations
    annotation = annotations.get(pic_id, {})
    if annotation.get("color") is None or annotation.get("category") is None:
        return None

    geom = feature.get("geometry", {})
    coords = geom.get("coordinates", [None, None])

    # Image URL from the assets
    assets = feature.get("assets", {})
    if "sd" in assets:
        image_url = assets["sd"]["href"]
    elif "hd" in assets:
        image_url = assets["hd"]["href"]
    else:
        image_url = None

    if coords[0] is None or coords[1] is None:
        return None

    props = {
        "id": pic_id,
        "sequence_title": annotation["title"],
        "image_url": image_url,
        "user": user_uuid,
        "color": annotation["color"],
        "category": annotation["category"],
    }

    return {
        "type": "Feature",
        "geometry": {
            "type": "Point",
            "coordinates": [coords[0], coords[1]],
        },
        "properties": props,
    }

# ─────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────
def main():
    print("🔍 Fetching your sequences...")

    annotations = load_annotations()
    print(f"   🎨 {len(annotations)} annotations loaded\n")

    # Fetch sequences for all users
    sequences = []
    for user_uuid in USER_UUIDS:
        print(f"👤 User {user_uuid}...")
        user_sequences = get_user_sequences(user_uuid)
        print(f"   📁 {len(user_sequences)} sequences found\n")
        sequences.extend(user_sequences)

    features = []
    for i, seq in enumerate(sequences):
        print(f"  📸 Sequence {i+1}/{len(sequences)}...")

        # Sequence photos
        photos = get_sequence_photos(seq["url"])
        for feature in photos:
            photo_feature = extract_photo_feature(
                feature, seq["user"], annotations
            )
            if photo_feature:
                features.append(photo_feature)
        print(f"     → {len(photos)} photos")

    print(f"\n✅ Total: {len(features)} photos")

    # Build the GeoJSON FeatureCollection
    geojson = {
        "type": "FeatureCollection",
        "features": features,
    }

    # Save
    with open(OUTPUT_GEOJSON, "w", encoding="utf-8") as f:
        json.dump(geojson, f, ensure_ascii=False, indent=2)
    print(f"💾 File saved: {OUTPUT_GEOJSON}")

    return 0 if features else 1

if __name__ == "__main__":
    sys.exit(main())