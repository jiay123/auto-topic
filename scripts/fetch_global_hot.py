# -*- coding: utf-8 -*-
"""08:30 国外热榜（中文版）→ Server酱推送

数据源：Hacker News 官方免费 API（https://hacker-news.firebaseio.com，无需 key）
做法：取今天最热的 8 条，标题机翻成中文，保留原文标题 + 分数 + 讨论数 + 链接。
跑在哪：GitHub Actions 云端（每天 08:30 北京时间），电脑不开机也照发。
去重：global_hot_state.json 记当天已推，重复跑不会推第二遍。
"""
import os
import sys
import json
import html
import time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

import requests

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(BASE, "global_hot_state.json")
HN = "https://hacker-news.firebaseio.com/v0"
HEADERS = {"User-Agent": "Mozilla/5.0 (auto-topic global hot)"}

SENDKEY = os.environ.get("SENDKEY", "")
if not SENDKEY:
    try:
        with open(os.path.join(BASE, ".env"), encoding="utf-8") as f:
            for line in f:
                if line.startswith("SENDKEY="):
                    SENDKEY = line.split("=", 1)[1].strip()
                    break
    except Exception:
        pass


def get_json(url, timeout=15):
    r = requests.get(url, headers=HEADERS, timeout=timeout)
    r.raise_for_status()
    return r.json()


def translate(text):
    """英文→中文。先 Google 免费端点，再 MyMemory 兜底，都不行就留原文。"""
    if not text:
        return text
    if any("\u4e00" <= ch <= "\u9fff" for ch in text):
        return text
    try:
        r = requests.get(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": "auto", "tl": "zh-CN", "dt": "t", "q": text},
            headers=HEADERS,
            timeout=15,
        )
        if r.status_code == 200:
            data = r.json()
            out = "".join(seg[0] for seg in data[0] if seg and seg[0])
            if out.strip():
                return out.strip()
    except Exception:
        pass
    try:
        r = requests.get(
            "https://api.mymemory.translated.net/get",
            params={"q": text, "langpair": "en|zh-CN"},
            headers=HEADERS,
            timeout=15,
        )
        if r.status_code == 200:
            out = (r.json().get("responseData") or {}).get("translatedText") or ""
            if out.strip():
                return html.unescape(out.strip())
    except Exception:
        pass
    return text


def fetch_top(limit=8):
    ids = get_json("%s/topstories.json" % HN)[:40]

    def one(i):
        try:
            it = get_json("%s/item/%s.json" % (HN, i))
            if not it or it.get("type") != "story" or it.get("dead") or it.get("deleted"):
                return None
            return {
                "title": html.unescape(it.get("title") or ""),
                "score": it.get("score") or 0,
                "comments": it.get("descendants") or 0,
                "url": it.get("url") or "https://news.ycombinator.com/item?id=%s" % i,
                "hn": "https://news.ycombinator.com/item?id=%s" % i,
            }
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=10) as ex:
        items = [x for x in ex.map(one, ids) if x]
    items.sort(key=lambda x: x["score"], reverse=True)
    return items[:limit]


def main():
    today = datetime.now().strftime("%Y-%m-%d")
    try:
        with open(STATE, encoding="utf-8") as f:
            st = json.load(f)
    except Exception:
        st = {}
    if st.get("date") == today:
        print("今天已推过，跳过")
        return 0

    try:
        items = fetch_top(8)
    except Exception as e:
        print("抓取失败:", e)
        return 1
    if not items:
        print("没抓到条目")
        return 1

    lines = [
        "**❓ 这是什么**：国外技术圈（Hacker News）今天最热的话题。看老外在关心什么、找选题用。",
        "",
        "———",
        "",
    ]
    for i, it in enumerate(items, 1):
        zh = translate(it["title"])
        lines.append("**%d. %s**" % (i, zh))
        if zh.strip() != it["title"].strip():
            lines.append("原文：%s" % it["title"])
        lines.append("🔥 %s 分 · %s 条讨论" % (format(it["score"], ","), format(it["comments"], ",")))
        lines.append(it["url"])
        lines.append("")
        time.sleep(0.3)

    lines.append("———")
    lines.append("> 云端自动跑，电脑不开也照发。想看某条细节，回我编号。")
    desp = "\n\n".join(lines)

    if not SENDKEY:
        print("没有 SENDKEY，跳过推送")
        return 1

    try:
        r = requests.post(
            "https://sctapi.ftqq.com/%s.send" % SENDKEY,
            data={"title": "🌍 国外热榜 %s（%d条）" % (datetime.now().strftime("%m-%d"), len(items)), "desp": desp},
            timeout=20,
        )
    except Exception as e:
        print("推送异常:", e)
        return 1

    print("推送结果:", r.text[:300])
    if '"code":0' in r.text:
        try:
            with open(STATE, "w", encoding="utf-8") as f:
                json.dump({"date": today, "count": len(items)}, f, ensure_ascii=False)
        except Exception:
            pass
        print("推送完成：%d 条" % len(items))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
