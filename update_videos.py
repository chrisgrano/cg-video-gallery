"""Builds videos.json from the @chrisgranorealtor playlists shown on the chrisgrano.com Video Gallery.

Reads each playlist page (full list, playlist order) and falls back to the playlist's RSS feed.
No API key needed. If a playlist can't be read, its last good list is kept.
Writes the file only when something changed."""
import html
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

SECTIONS = [
    {"key": "sellers", "title": "For Sellers", "playlist": "PLEubF1w1Df6E"},
    {"key": "buyers", "title": "For Buyers", "playlist": "PLDqt4Tx8in6s"},
]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "videos.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]")


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9",
                                               "Cookie": "CONSENT=YES+1; SOCS=CAI"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def clean_title(t):
    t = EMOJI.sub("", html.unescape(t or ""))
    return re.sub(r"\s+", " ", t).strip()


def from_page(pl):
    page = get("https://www.youtube.com/playlist?list=" + pl + "&hl=en")
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", page, re.S)
    if not m:
        raise RuntimeError("no ytInitialData on the playlist page")
    out = []

    def walk(x):
        if isinstance(x, dict):
            r = x.get("playlistVideoRenderer")
            if r and r.get("videoId"):
                runs = (r.get("title") or {}).get("runs") or [{}]
                out.append({"id": r["videoId"], "title": runs[0].get("text", "")})
                return
            lv = x.get("lockupViewModel")
            if lv and lv.get("contentId") and lv.get("contentType", "LOCKUP_CONTENT_TYPE_VIDEO").endswith("VIDEO"):
                meta = (lv.get("metadata") or {}).get("lockupMetadataViewModel") or {}
                out.append({"id": lv["contentId"], "title": (meta.get("title") or {}).get("content", "")})
                return
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(json.loads(m.group(1)))
    return out


def from_feed(pl):
    root = ET.fromstring(get("https://www.youtube.com/feeds/videos.xml?playlist_id=" + pl))
    return [{"id": e.findtext("yt:videoId", namespaces=NS), "title": e.findtext("a:title", namespaces=NS)}
            for e in root.findall("a:entry", NS)]


def videos_for(pl):
    errors = []
    for fn in (from_page, from_feed):
        try:
            seen, out = set(), []
            for v in fn(pl):
                vid = (v.get("id") or "").strip()
                if re.fullmatch(r"[\w-]{11}", vid) and vid not in seen:
                    seen.add(vid)
                    out.append({"id": vid, "title": clean_title(v.get("title"))})
            if out:
                return out
            errors.append(fn.__name__ + ": no videos")
        except Exception as e:  # noqa: BLE001
            errors.append(fn.__name__ + ": " + str(e))
    raise RuntimeError("playlist " + pl + ": " + "; ".join(errors))


def main():
    try:
        with open(OUT) as f:
            old = json.load(f)
    except Exception:  # noqa: BLE001
        old = {}
    sections = []
    for s in SECTIONS:
        try:
            vids = videos_for(s["playlist"])
        except Exception as e:  # noqa: BLE001
            print("warning: " + str(e) + "; keeping the last good list", file=sys.stderr)
            vids = next((o["videos"] for o in old.get("sections", []) if o.get("key") == s["key"]), [])
        print(s["title"] + ": " + str(len(vids)) + " videos")
        sections.append(dict(s, videos=vids))
    if not any(s["videos"] for s in sections):
        sys.exit("no videos found in any playlist; not writing")
    if old.get("sections") == sections:
        print("no change")
        return
    with open(OUT, "w") as f:
        json.dump({"sections": sections}, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print("updated videos.json")


if __name__ == "__main__":
    main()
