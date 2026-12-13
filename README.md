# mobility-status

Project aimed at creating a uMap of the cycling network in Digne-les-Bains.

## How it works

Photos are uploaded to [Panoramax](https://panoramax.openstreetmap.fr/)
("lyse" account), then automatically exported as GeoJSON
(`data.geojson`) by [`panoramax_export.py`](panoramax_export.py).

A [GitHub Actions workflow](.github/workflows/update-photos.yml) regenerates
the file every day at 4 AM (UTC) and commits it, so the URL below always
serves up-to-date data:

```
https://raw.githubusercontent.com/digneavelo/mobility-status/main/data.geojson
```

Use this URL in uMap as a "remote data" layer (geojson format, "dynamic"
option checked).

## Manual annotations (color and category)

The [`curated.json`](curated.json) file lets you add three pieces of
information to each photo:

- `color`: `green`, `yellow`, `orange`, `red`, `purple` or `pink`
- `category`: `infrastructure`, `security`, `signs` or `parking`
- `title`: description exported as the `sequence_title` property in `data.geojson`

Each key under `photos` is the photo ID (the `id` property in `data.geojson`):

```json
{
  "photos": {
    "64dd33db-ebe2-4260-83a5-c063a5887727": {
      "color": "orange",
      "category": "security",
      "title": "Short description of the photo"
    }
  },
  "ignored": ["2b6d58c3-caed-4bea-acab-d706cd6be56b"]
}
```

These annotations are merged into `data.geojson` (`color`, `category` and
`sequence_title` properties) on every run of the script. To add or change an annotation, edit
`curated.json` and commit — the next workflow run (or a manual run) will
update the GeoJSON file.

To exclude a photo from the map without classifying it (e.g. an off-topic
picture), add its ID to the `ignored` list — it will not appear in
`data.geojson` and its curation issue (if any) is closed automatically.

In uMap, these values can be used with the layer's **conditional style rules**:

- marker **color** based on the `color` property;
- marker **pictogram** based on the `category` property
  (infrastructure → road icon, security → warning sign icon,
  parking → parking icon).

## Curation issues

When a new photo is uploaded to Panoramax and its ID is neither under
`photos` nor in `ignored` in `curated.json`, [curation.py](curation.py) opens a GitHub issue labeled
[`curation`](https://github.com/digneavelo/mobility-status/issues?q=label%3Acuration)
with the photo ID, a link to the photo on Panoramax and a link to its
location on OpenStreetMap, so you can classify it.

Once you add the photo ID under `photos` (or in `ignored`) in `curated.json`
and commit, the issue is closed automatically on the next workflow run.
