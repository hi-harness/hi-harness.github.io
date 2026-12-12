"""Refresh the public contributor snapshot independently of manual website releases."""
import base64
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

OUTPUT = Path("assets/contributors.json")
REPO = "https://api.github.com/repos/hi-harness/hi-harness/"


def pages(endpoint):
    headers = {"Accept": "application/vnd.github+json"}
    if token := os.environ.get("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + token
    separator = "&" if "?" in endpoint else "?"
    page = 1
    while True:
        url = f"{REPO}{endpoint}{separator}per_page=100&page={page}"
        with urlopen(Request(url, headers=headers), timeout=30) as response:
            items = json.load(response)
        if not isinstance(items, list):
            raise ValueError(f"Invalid GitHub response at {endpoint}")
        yield from items
        if len(items) < 100:
            return
        page += 1


def collect(users, pulls):
    people = {}

    def include(user):
        if not user or user["type"] != "User":
            return None
        if not isinstance(user["id"], int) or not re.fullmatch(r"[A-Za-z0-9-]+", user["login"]):
            raise ValueError("Invalid GitHub user")
        return people.setdefault(user["id"], {"name": user["login"], "prs": []})

    for user in users:
        include(user)
    if not people:
        raise ValueError("Missing contributor list")
    seen = set()
    for pr in pulls:
        if not pr["merged_at"] or pr["number"] in seen:
            continue
        person = include(pr["user"])
        if person:
            seen.add(pr["number"])
            person["prs"].append({"n": pr["number"], "t": pr["title"], "date": pr["merged_at"]})
    if not seen:
        raise ValueError("Missing merged PRs")
    for person in people.values():
        # Search can display at most twelve merges per author.
        person["prs"] = sorted(person["prs"], key=lambda p: (p["date"], p["n"]), reverse=True)[:12]
    return people


def avatar(uid):
    # Fetch only the fixed avatar host and never send it the GitHub token.
    with urlopen(f"https://avatars.githubusercontent.com/u/{uid}?v=4&s=160", timeout=20) as response:
        kind = response.headers.get_content_type()
        image = response.read(512001)
    if kind not in {"image/png", "image/jpeg", "image/webp", "image/gif"} or not 0 < len(image) <= 512000:
        raise ValueError(f"Invalid avatar for {uid}")
    return f"data:{kind};base64," + base64.b64encode(image).decode("ascii")


def update():
    records = collect(pages("contributors"), pages("pulls?state=closed&sort=updated&direction=desc"))
    with ThreadPoolExecutor(max_workers=4) as pool:
        for uid, img in zip(records, pool.map(avatar, records)):
            records[uid]["img"] = img
    people = sorted(records.values(), key=lambda p: p["name"].lower())
    people.sort(key=lambda p: p["prs"][0]["date"] if p["prs"] else "", reverse=True)
    print(f"{len(people)} contributors")
    if OUTPUT.exists() and json.loads(OUTPUT.read_bytes())["people"] == people:
        print("No changes")
        return
    snapshot = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "people": people}
    temp = OUTPUT.with_suffix(".tmp")
    temp.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(OUTPUT)


if __name__ == "__main__":
    update()
