#!/usr/bin/env python3
"""Temporary public watch-metadata diagnostic; no account credentials are used."""
import json
import re
import urllib.error
import urllib.request
from pathlib import Path

video_id = "Kr4EQDVETuA"
report = {"videoId": video_id, "sources": []}
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:102.0) Gecko/20100101 Firefox/102.0",
    "Accept-Language": "en-US,en;q=0.9",
}


def find(node, key):
    found = []
    if isinstance(node, dict):
        if key in node:
            found.append(node[key])
        for value in node.values():
            found.extend(find(value, key))
    elif isinstance(node, list):
        for value in node:
            found.extend(find(value, key))
    return found


def summarize(source, data):
    panels = find(data, "engagementPanelSectionListRenderer")
    return {
        "source": source,
        "errors": find(data, "error"),
        "musicSections": find(data, "videoDescriptionMusicSectionRenderer"),
        "metadataRows": find(data, "metadataRowRenderer"),
        "musicShelves": find(data, "musicDescriptionShelfRenderer"),
        "panelSummaries": [
            {"targetId": panel.get("targetId"), "contentKeys": list(panel.get("content", {}))}
            for panel in panels if isinstance(panel, dict)
        ],
        "musicRelatedKeys": sorted({
            key for key in keys(data) if "music" in key.lower() or "description" in key.lower()
        }),
    }


def keys(node):
    result = []
    if isinstance(node, dict):
        result.extend(node.keys())
        for value in node.values():
            result.extend(keys(value))
    elif isinstance(node, list):
        for value in node:
            result.extend(keys(value))
    return result


page = ""
try:
    request = urllib.request.Request(
        f"https://www.youtube.com/watch?v={video_id}&hl=en", headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        page = response.read().decode("utf-8")
    marker = re.search(r"(?:var\s+)?ytInitialData\s*=\s*", page)
    if marker:
        data, _ = json.JSONDecoder().raw_decode(page[marker.end():])
        report["sources"].append(summarize("watch HTML", data))
    else:
        report["sources"].append({"source": "watch HTML", "error": "No ytInitialData assignment"})
except (urllib.error.URLError, ValueError) as error:
    report["sources"].append({"source": "watch HTML", "error": str(error)})

versions = ["2.20230206.06.00"]
version = re.search(r'"INNERTUBE_CLIENT_VERSION"\s*:\s*"([^"]+)"', page)
if version and version.group(1) not in versions:
    versions.append(version.group(1))
for version in versions:
    payload = {
        "context": {"client": {
            "clientName": "WEB", "clientVersion": version, "hl": "en", "gl": "US",
            "clientScreen": "WATCH", "originalUrl": f"https://www.youtube.com/watch?v={video_id}",
        }},
        "videoId": video_id, "autonavState": "STATE_OFF", "captionsRequested": False,
        "contentCheckOk": True, "racyCheckOk": True,
    }
    request = urllib.request.Request(
        "https://www.youtube.com/youtubei/v1/next?alt=json&prettyPrint=false",
        data=json.dumps(payload).encode(),
        headers={**headers, "Content-Type": "application/json", "X-YouTube-Client-Name": "1",
                 "X-YouTube-Client-Version": version, "X-Goog-Api-Format-Version": "1",
                 "Referer": f"https://www.youtube.com/watch?v={video_id}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.load(response)
        report["sources"].append(summarize(f"next WEB {version}", data))
    except (urllib.error.URLError, ValueError) as error:
        report["sources"].append({"source": f"next WEB {version}", "error": str(error)})

Path("music-diagnostic.json").write_text(json.dumps(report, indent=2))
for source in report["sources"]:
    print(source["source"], "error:", source.get("error", source.get("errors", [])),
          "music sections:", len(source.get("musicSections", [])),
          "legacy rows:", len(source.get("metadataRows", [])),
          "panels:", source.get("panelSummaries", []))
