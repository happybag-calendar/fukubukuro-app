# -*- coding: utf-8 -*-
"""福袋カレンダーの「年間予約日程」(category1)の月別ページを読み取って、
アプリ用の past_data.js を作ります(検索用: お店ごとの一番新しい日程 / カレンダー用: 年間の日程すべて)。
うまく読み取れなかったときは、今の past_data.js をそのまま残します(アプリは壊れません)。"""
import datetime as dt
import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup

BASE = Path(__file__).resolve().parent
SITE = "https://happy-bag.biz/"
INDEX_URL = SITE + "category1/"
OUT = BASE / "past_data.js"
STATUS_WORDS = ["速報", "予告", "更新", "変更", "延期", "中止", "終了", "完売", "抽選", "先着", "人気"]
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; HappyBagCalendarOwner)"}


def fetch(url):
    import requests
    r = requests.get(url, timeout=30, headers=HEADERS)
    r.raise_for_status()
    raw = r.content
    for enc in ("cp932", "utf-8", "euc-jp"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("cp932", errors="replace")


def month_pages(html):
    """一覧ページから「1月」〜「12月」の月別ページを、新しい年の分(先に出てくる12ページ)だけ取り出す。"""
    soup = BeautifulSoup(html, "html.parser")
    pages, seen_month, seen_href = [], set(), set()
    for a in soup.find_all("a", href=True):
        m = re.fullmatch(r"(\d{1,2})月", a.get_text(strip=True))
        h = re.search(r"(entry\d+\.html)", a["href"])
        if not (m and h):
            continue
        month, href = int(m.group(1)), h.group(1)
        if month in seen_month or href in seen_href:
            continue
        seen_month.add(month)
        seen_href.add(href)
        pages.append((month, href))
        if len(pages) == 12:
            break
    return pages


def parse_month(html, year, month):
    soup = BeautifulSoup(html, "html.parser")
    body = soup.find(id="text1")
    if body is None:
        return []
    out, day = [], None
    for el in body.find_all("div", recursive=False):
        text = el.get_text(" ", strip=True)
        d = re.fullmatch(r"(\d{1,2})日(?:\s*[（(].*?[）)])?", text)
        if d:
            day = int(d.group(1))
            continue
        if not day:
            continue
        first = el.find("p")
        head = first.get_text("", strip=True) if first else ""
        if not re.search(r"【[^】]+】", head) or "【お知らせ】" in head:
            continue
        a = el.find("a", href=re.compile(r"entry\d+\.html"))
        if a is None:
            continue
        shop = re.sub(r"[\s　]+", " ", a.get_text(" ", strip=True)).strip()
        shop = re.sub(r"\s*\d{1,2}時(?:\d{1,2}分)?.*$", "", shop).strip()
        if not shop:
            continue
        after = head.split(a.get_text("", strip=True), 1)[-1]
        tm = re.search(r"(\d{1,2})時(?:(\d{1,2})分)?", after) or re.search(r"(\d{1,2})時(?:(\d{1,2})分)?", a.get_text("", strip=True))
        time = f"{int(tm.group(1))}:{int(tm.group(2) or 0):02d}" if tm else ""
        try:
            date = dt.date(year, month, day).isoformat()
        except ValueError:
            continue
        genres = re.findall(r"【([^】]+)】", head)
        tags = [w for w in STATUS_WORDS if w in after]
        for w in list(genres):
            if w in STATUS_WORDS:
                genres.remove(w)
                if w not in tags:
                    tags.append(w)
        if not genres:
            genres = ["予告"] if "予告" in tags else ["その他"]
        out.append({"date": date, "time": time, "shop": shop, "genres": genres, "tags": tags,
                    "link": re.search(r"(entry\d+\.html)", a["href"]).group(1)})
    return out


def main():
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date()
    try:
        pages = month_pages(fetch(INDEX_URL))
        rows = []
        for month, href in pages:
            year = today.year if month <= today.month else today.year - 1
            rows += parse_month(fetch(SITE + "category1/" + href), year, month)
    except Exception as e:      # 読み取れなくても、今のファイルを残して終わる
        print("年間予約日程を読み取れませんでした:", e)
        return 0
    # カレンダー用: 年間の日程をすべて(同じ日・同じ店・同じ時刻は1つに)
    year, seen = [], set()
    for r in sorted(rows, key=lambda r: (r["date"], r["time"] or "99:99")):
        k = (r["date"], r["shop"], r["time"])
        if k in seen:
            continue
        seen.add(k)
        year.append({"date": r["date"], "genres": r["genres"], "shop": r["shop"], "time": r["time"], "tags": r["tags"], "link": r["link"]})
    rows = [{"date": r["date"], "time": r["time"], "shop": r["shop"], "link": r["link"]} for r in rows if r["date"] < today.isoformat()]
    if len(rows) < 200:
        print(f"件数が想定外({len(rows)}件)なので、今のファイルを残します")
        return 0
    # お店(記事ページ)ごとに、一番新しい日程を1つだけ残す。ほかの呼び名は検索用に alt へ
    best, names = {}, {}
    for r in sorted(rows, key=lambda r: (r["date"], r["time"])):
        best[r["link"]] = r
        names.setdefault(r["link"], [])
        if r["shop"] not in names[r["link"]]:
            names[r["link"]].append(r["shop"])
    entries = []
    for link, r in best.items():
        alt = [n for n in names[link] if n != r["shop"]]
        e = dict(r)
        if alt:
            e["alt"] = "／".join(alt)[:200]
        entries.append(e)
    entries.sort(key=lambda r: r["date"], reverse=True)
    old = None
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text(encoding="utf-8").splitlines()[0].split("=", 1)[1].rstrip().rstrip(";")).get("entries")
        except Exception:
            old = None
    old_year = None
    if OUT.exists():
        try:
            m = re.search(r"window\.YEAR_DATA = (.*);\s*$", OUT.read_text(encoding="utf-8"), re.S)
            old_year = json.loads(m.group(1)).get("entries") if m else None
        except Exception:
            old_year = None
    if old == entries and old_year == year:
        print(f"すでに始まった福袋の一覧は変わっていません({len(entries)}件)")
        return 0
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M")
    payload = {"updated": now, "entries": entries}
    OUT.write_text("window.PAST_DATA = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n"
                   + "window.YEAR_DATA = " + json.dumps({"updated": now, "entries": year}, ensure_ascii=False, separators=(",", ":")) + ";\n",
                   encoding="utf-8")
    print(f"すでに始まった福袋の一覧を更新しました({len(entries)}件)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
