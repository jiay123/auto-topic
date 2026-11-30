# -*- coding: utf-8 -*-
"""08:30 国外热榜（中文版，带白话简介）→ Server酱推送

数据源：Hacker News 官方免费 API（无需 key）
每条给：中文标题 + 「这啥意思」2-3 句白话 + 原文标题 + 分数/讨论 + 链接

白话简介三层兜底（v2，2026-11-30 修）：
  1) 直接抓原文正文
  2) r.jina.ai 免费代理（治 403 / JS 渲染 / 超时）
  3) HN 评论区（热门帖必有讨论，抓高赞几条翻中文）
  4) 标题兜底（Show HN / Ask HN / 普通文章，保证永远有内容）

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
            timeout=8,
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


def _strip_html(s):
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", s)
    s = html.unescape(re.sub(r"(?s)<[^>]+>", " ", s))
    return re.sub(r"\s+", " ", s).strip()


# 抓到的正文里如果出现这些，说明是登录墙/反爬页，不是正文
JUNK_PATTERNS = (
    "signed in through another tab", "sign in to continue", "enable javascript",
    "access denied", "403 forbidden", "just a moment", "are you a robot",
    "verify you are human", "checking your browser", "cookie policy",
    "subscribe to continue", "log in to continue", "please log in",
    "you are signed in", "reload to refresh",
)


def is_junk(text):
    tl = (text or "").lower()
    return any(k in tl for k in JUNK_PATTERNS)


def _github_issue_text(url):
    """GitHub issue 专门走 API，免费可靠，不受登录墙影响。"""
    m = re.match(r"https?://github\.com/([^/]+)/([^/]+)/issues/(\d+)", url)
    if not m:
        return ""
    owner, repo, num = m.group(1), m.group(2), m.group(3)
    try:
        r = requests.get("https://api.github.com/repos/%s/%s/issues/%s" % (owner, repo, num),
                         headers=dict(HEADERS, Accept="application/vnd.github+json"), timeout=10)
        if r.status_code == 200:
            d = r.json()
            body = _strip_html(d.get("body") or "")
            title = d.get("title") or ""
            t = (title + "。 " + body).strip()
            if len(t) > 20 and not is_junk(t):
                return t[:900]
    except Exception:
        pass
    return ""


def _direct_text(url):
    """直接抓网页正文前几段（只要 <p> 里够长的）。"""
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


def _jina_text(url, timeout=25):
    """r.jina.ai 免费代理：把任意网页转成纯文本。治 403 / JS 渲染 / 超时。"""
    try:
        r = requests.get("https://r.jina.ai/" + url, headers={"User-Agent": UA, "Accept": "text/plain"}, timeout=timeout)
        if r.status_code != 200:
            return ""
        t = r.text
        # 去掉 jina 自己的头部信息
        t = re.sub(r"(?is)^Title:.*", "", t, count=1)
        t = re.sub(r"(?is)URL Source:.*", "", t, count=1)
        t = re.sub(r"(?is)Markdown Content:", "", t)
        t = re.sub(r"(?is)!\[[^\]]*\]\([^)]*\)", " ", t)
        t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
        t = re.sub(r"[#*>`_~-]{2,}", " ", t)
        t = re.sub(r"\s+", " ", t).strip()
        return t[:1000]
    except Exception:
        return ""


def page_text(url):
    """正文：GitHub issue 走 API → 直接抓 → jina 代理。全部过滤登录墙。"""
    if "github.com" in url:
        g = _github_issue_text(url)
        if len(g) >= 60:
            return g
    t = _direct_text(url)
    if len(t) >= 80 and not is_junk(t):
        return t
    t2 = _jina_text(url)
    if len(t2) >= 80 and not is_junk(t2):
        return t2
    return ""


def hn_comments_text(item_id, max_kids=6):
    """HN 评论区兜底：抓前几条评论，拼起来。热门帖一定有料。"""
    try:
        it = get_json("%s/item/%s.json" % (HN, item_id))
        kids = (it or {}).get("kids") or []
    except Exception:
        return ""
    kids = kids[:max_kids]
    if not kids:
        return ""

    def one(k):
        try:
            c = get_json("%s/item/%s.json" % (HN, k), timeout=10)
            if not c or c.get("deleted") or c.get("dead"):
                return ""
            return _strip_html(c.get("text") or "")
        except Exception:
            return ""

    with ThreadPoolExecutor(max_workers=6) as ex:
        texts = [x for x in ex.map(one, kids) if len(x) > 50]
    if not texts:
        return ""
    texts.sort(key=len, reverse=True)
    return " ".join(texts[:3])[:900]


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


def title_fallback(title, url, zh_title):
    """最后一层：按标题类型生成一句人话，绝不返回空。"""
    host = ""
    try:
        host = re.sub(r"^www\.", "", url.split("/")[2])
    except Exception:
        pass
    t = (title or "").strip()
    tl = t.lower()
    if tl.startswith("show hn"):
        return "有人做了个新东西发到 HN 上求反馈：%s" % zh_title
    if tl.startswith("ask hn"):
        return "HN 上有人在问：%s" % zh_title
    if "launch" in tl or "launched" in tl:
        return "有人在 HN 上宣布发布：%s" % zh_title
    if host:
        return "这条在讨论：%s（原文来自 %s）" % (zh_title, host)
    return "这条在讨论：%s" % zh_title


def fetch_top(limit=8):
    ids = get_json("%s/topstories.json" % HN)[:40]

    def one(i):
        try:
            it = get_json("%s/item/%s.json" % (HN, i))
            if not it or it.get("type") != "story" or it.get("dead") or it.get("deleted"):
                return None
            return {
                "id": i,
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


def build_brief(it, zh_title=""):
    """一条的白话简介。顺序：原文正文 → jina → HN评论 → 标题兜底。永不返回空。"""
    # 1) HN 自述 + 原文正文
    raw = ""
    if it.get("selftext"):
        raw = _strip_html(it["selftext"])
    if len(raw) < 120:
        raw = page_text(it["url"])
    if len(raw) >= 80 and not is_junk(raw):
        zh = translate(raw)
        s = cut_sentences(zh, n=3, limit=170)
        if s and not s.startswith("http"):
            return s
    # 2) HN 评论区
    c = hn_comments_text(it.get("id")) if it.get("id") else ""
    if len(c) >= 60:
        zh = translate(c)
        s = cut_sentences(zh, n=3, limit=170)
        if s and not s.startswith("http"):
            return "老外讨论：" + s
    # 3) 标题兜底
    return title_fallback(it.get("title", ""), it.get("url", ""), zh_title or translate(it.get("title", "")))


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

    zh_titles = [translate(it["title"]) for it in items]

    # 简介并行生成
    with ThreadPoolExecutor(max_workers=8) as ex:
        briefs = list(ex.map(lambda p: build_brief(p[0], p[1]), zip(items, zh_titles)))

    lines = [
        "**❓ 这是什么**：国外技术圈（Hacker News）今天最热的话题，看老外在关心什么、顺便找选题。",
        "",
        "———",
        "",
    ]
    for i, (it, brief, zh) in enumerate(zip(items, briefs, zh_titles), 1):
        lines.append("**%d. %s**" % (i, zh))
        lines.append("💡 这啥意思：%s" % brief)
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
        print("推送完成：%d 条" % len(items))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
