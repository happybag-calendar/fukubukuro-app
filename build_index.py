# -*- coding: utf-8 -*-
"""福袋カレンダーのサイトマップ(sitemap.html)を読み取って、アプリの検索用の search_index.js を作ります。
店の名前と記事ページのリンクだけを入れます(日付は入れません)。
うまく読み取れなかったときは、今の search_index.js をそのまま残します(アプリは壊れません)。"""
import datetime as dt
import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup

BASE = Path(__file__).resolve().parent
URL = "https://happy-bag.biz/sitemap.html"
OUT = BASE / "search_index.js"


def load_html():
    if len(sys.argv) > 1:   # テスト用: 保存したHTMLを読む
        return Path(sys.argv[1]).read_text(encoding="utf-8")
    import requests
    r = requests.get(URL, timeout=30, headers={"User-Agent": "Mozilla/5.0 (compatible; HappyBagCalendarOwner)"})
    r.raise_for_status()
    raw = r.content
    for enc in ("cp932", "utf-8", "euc-jp"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("cp932", errors="replace")


def parse(html):
    soup = BeautifulSoup(html, "html.parser")
    items, seen = [], set()
    for a in soup.find_all("a", href=True):
        m = re.search(r"(entry\d+\.html)", a["href"])
        if not m:
            continue
        name = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
        if not name or len(name) > 40:
            continue
        key = (m.group(1), name)
        if key in seen:
            continue
        seen.add(key)
        items.append({"n": name, "l": m.group(1)})
    return items


def main():
    try:
        items = parse(load_html())
    except Exception as e:      # 読み取れなくても、今のファイルを残して終わる
        print("サイトマップを読み取れませんでした:", e)
        return 0
    if not (200 <= len(items) <= 5000):
        print(f"ページの数が想定外({len(items)}件)なので、今のファイルを残します")
        return 0
    old = None
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text(encoding="utf-8").split("=", 1)[1].rstrip().rstrip(";")).get("items")
        except Exception:
            old = None
    if old == items:
        print(f"検索用の一覧は変わっていません({len(items)}件)")
        return 0
    payload = {"updated": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M"), "items": items}
    OUT.write_text("window.SEARCH_INDEX = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    print(f"検索用の一覧を更新しました({len(items)}件)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
