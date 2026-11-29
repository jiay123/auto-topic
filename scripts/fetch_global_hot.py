# -*- coding: utf-8 -*-
"""08:30 国外热榜（中文版，带白话简介）→ Server酱推送

数据源：Hacker News 官方免费 API（无需 key）
每条给：中文标题 + 「这啥意思」2-3 句白话 + 原文标题 + 分数/讨论 + 链接
白话简介做法：抓原网页正文前几段 → 翻成中文 → 压成 2-3 句（0 成本，不依赖任何大模型）
跑在哪：GitHub Actions 云端（每天 08:30 北京时间），电脑不开机也照发
去重：global_hot_state.json 记当天已推
"""
import os
import re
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
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
HEADERS = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}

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
    text = text[:1800]
    try:
        r = requests.get(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": "auto", "tl": "zh-CN", "dt": "t", "q": text},
            headers=HEADERS,
            timeout=20,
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
            params={"q": text[:500], "langpair": "en|zh-CN"},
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


def page_text(url):
    """抓网页正文前几段（只要 <p> 里够长的），抓不到返回空。"""
    try:
        r = requests.get(url, headers=HEADERS, timeout=12)
        if r.status_code != 200:
            return ""
        ctype = r.headers.get("Content-Type", "")
        if "html" not in ctype.lower():
            return ""
        h = r.text
        h = re.sub(r"(?is)<(script|style|nav|header|footer|aside|form|noscript)[^>]*>.*?</\1>", " ", h)
        m = re.search(r"(?is)<article[^>]*>(.*?)</article>", h)
        body = m.group(1) if m else h
        paras = re.findall(r"(?is)<p[^>]*>(.*?)</p>", body)
        out = []
        for p in paras:
            t = html.unescape(re.sub(r"(?s)<[^>]+>", " ", p))
            t = re.sub(r"\s+", " ", t).strip()
            if len(t) > 60:
                out.append(t)
            if len(out) >= 3:
                break
        return " ".join(out)[:900]
    except Exception:
        return ""


def cut_sentences(text, n=3, limit=160):
    """只留前 n 句，最多 limit 字。"""
    text = re.sub(r"\s+", " ", text).strip()
    parts = re.split(r"(?<=[。！？!?])", text)
    out = ""
    cnt = 0
    for p in parts:
        p = p.strip()
        if not p:
            continue
        out += p
        cnt += 1
        if cnt >= n or len(out) >= limit:
            break
    out = out.strip()
    if len(out) > limit:
        out = out[:limit].rstrip() + "…"
    return out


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
                "selftext": it.get("text") or "",
            }
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=10) as ex:
        items = [x for x in ex.map(one, ids) if x]
    items.sort(key=lambda x: x["score"], reverse=True)
    return items[:limit]


def build_brief(it):
    """一条的白话简介：优先原文正文，其次 HN 自述，最后只翻标题。"""
    raw = ""
    if it.get("selftext"):
        raw = html.unescape(re.sub(r"(?s)<[^>]+>", " ", it["selftext"]))
    if len(raw) < 120:
        raw = page_text(it["url"])
    if len(raw) >= 80:
        zh = translate(raw)
        s = cut_sentences(zh, n=3, limit=170)
        if s and not s.startswith("http"):
            return s
    return ""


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

    # 简介并行生成
    with ThreadPoolExecutor(max_workers=8) as ex:
        briefs = list(ex.map(build_brief, items))

    lines = [
        "**❓ 这是什么**：国外技术圈（Hacker News）今天最热的话题，看老外在关心什么、顺便找选题。",
        "",
        "———",
        "",
    ]
    for i, (it, brief) in enumerate(zip(items, briefs), 1):
        zh = translate(it["title"])
        lines.append("**%d. %s**" % (i, zh))
        if brief:
            lines.append("💡 这啥意思：%s" % brief)
        else:
            lines.append("💡 这啥意思：这条没抓到正文，点下面链接看原文。")
        if zh.strip() != it["title"].strip():
            lines.append("原文：%s" % it["title"])
        lines.append("🔥 %s 分 · %s 条讨论" % (format(it["score"], ","), format(it["comments"], ",")))
        lines.append(it["url"])
        lines.append("")

    lines.append("———")
    lines.append("> 云端自动跑，电脑不开也照发。想看某条细节，回我编号。")
    desp = "\n\n".join(lines)

    if not SENDKEY:
        print("没有 SENDKEY，跳过推送")
        return 1

    try:
        r = requests.post(
            "https://sctapi.ftqq.com/%s.send" % SENDKEY,
            data={"title": "🌍 国外热榜 %s（%d条·带白话简介）" % (datetime.now().strftime("%m-%d"), len(items)), "desp": desp},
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
        print("推送完成：%d 条（其中 %d 条带简介）" % (len(items), sum(1 for b in briefs if b)))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
