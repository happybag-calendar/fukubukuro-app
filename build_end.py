# -*- coding: utf-8 -*-
"""終了日カレンダー(entry1122)を読み取って、アプリ用の end_data.js を作ります。
終わった日の分は、サイトから消えてもアプリには残します。
うまく読み取れなかったときは、今の end_data.js をそのまま残します(アプリは壊れません)。"""
import datetime as dt
import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup

BASE = Path(__file__).resolve().parent
URL = "https://happy-bag.biz/entry1122.html"
OUT = BASE / "end_data.js"
KEYS = ("date", "time", "shop", "link", "note")


def load_html():
    if len(sys.argv) > 1:  # 確認用: 保存したファイルから読む
        return Path(sys.argv[1]).read_text(encoding="utf-8")
    import requests
    r = requests.get(URL, timeout=30, headers={"User-Agent": "Mozilla/5.0 (compatible; HappyBagCalendarOwner)"})
    r.raise_for_status()
    return r.content.decode("cp932", errors="replace")


def full_date(month, day, today):
    d = dt.date(today.year, month, day)
    if (today - d).days > 60:   # 2か月より前なら、来年のこと
        return d.replace(year=today.year + 1)
    if (d - today).days > 180:  # 半年より先なら、終わった去年のこと(年明けに残った12月の分)
        return d.replace(year=today.year - 1)
    return d


def parse(html, today):
    out = []
    for head in BeautifulSoup(html, "html.parser").find_all("div"):
        if head.find("div"):
            continue
        m = re.fullmatch(r"(\d{1,2})月(\d{1,2})日（[^）]*）\s*まで", head.get_text("", strip=True))
        if not m:
            continue
        date = full_date(int(m.group(1)), int(m.group(2)), today).isoformat()
        for row in head.find_next_siblings("div"):
            spans, name = row.find_all("span", recursive=False), row.find("b")
            if not spans or name is None:
                continue
            t = spans[0].get_text(strip=True)
            a = row.find("a", href=True)
            out.append({
                "date": date,
                "time": t if re.fullmatch(r"\d{2}:\d{2}", t) else "",
                "shop": name.get_text(strip=True),
                "link": re.sub(r"^(\./|https?://(www\.)?happy-bag\.biz/)", "", a["href"]) if a else "entry1122.html",
                "note": spans[1].get_text(strip=True) if len(spans) > 1 else "",
            })
    return out


def main():
    today = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=9)).date()
    new = parse(load_html(), today)
    old = []
    if OUT.exists():
        old = json.loads(re.search(r"END_DATA\s*=\s*(\{.*\})", OUT.read_text(encoding="utf-8"), re.S).group(1))["entries"]
    ahead = [e for e in old if e["date"] >= today.isoformat()]
    if not new or len(new) < len(ahead) * 0.5:  # 急に半分より減ったら、読み取り失敗とみなす
        print("終了日を読み取れませんでした。今のデータを残します:", len(new), "件")
        return 1
    seen = {tuple(e[k] for k in KEYS) for e in new}
    past = [e for e in old if e["date"] < today.isoformat() and tuple(e[k] for k in KEYS) not in seen]
    rows = sorted(past + new, key=lambda e: (e["date"], e["time"]))
    OUT.write_text("/* 終了日カレンダー(entry1122)と同じ内容。福袋が終わる日 */\nwindow.END_DATA={\"entries\":[\n"
                   + ",\n".join(json.dumps(e, ensure_ascii=False) for e in rows) + "\n]};\n", encoding="utf-8")
    print("終了日:", len(rows), "件")
    return 0


if __name__ == "__main__":
    sys.exit(main())
