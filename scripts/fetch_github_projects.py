"""Optimize fetch_github_projects.py - better formatting, clear sections"""
import os, sys, re, requests, json, random, time
from datetime import datetime, timedelta

today = datetime.now()
WEEK_MONDAY = (today - timedelta(days=today.weekday())).strftime("%Y-%m-%d")
DATE_7D = (today - timedelta(days=7)).strftime("%Y-%m-%d")
DATE_30D = (today - timedelta(days=30)).strftime("%Y-%m-%d")

SENDKEY = os.environ.get("SENDKEY", "")
GH_TOKEN = os.environ.get("GH_TOKEN", "")
BASE = os.path.join(os.path.dirname(__file__), "..")
if not SENDKEY or not GH_TOKEN:
    try:
        with open(os.path.join(BASE, ".env"), encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("SENDKEY=") and not SENDKEY:
                    SENDKEY = line.split("=", 1)[1]
                elif line.startswith("GH_TOKEN=") and not GH_TOKEN:
                    GH_TOKEN = line.split("=", 1)[1]
    except:
        pass
STATE_FILE = os.path.join(BASE, "state_github_projects.json")
HOT_FILE = os.path.join(BASE, "hot_rotation.json")
HISTORY_FILE = os.path.join(BASE, "recommended_history.json")
ARTICLE_DATA = os.path.join(BASE, "article_data.json")

HEADERS = {"Accept": "application/vnd.github.v3+json", "User-Agent": "auto-topic-bot"}
if GH_TOKEN: HEADERS["Authorization"] = f"Bearer {GH_TOKEN}"

PATTERNS = {
    "求职上岸": {"keywords": ["job", "career", "resume", "interview", "求职", "找工作", "简历", "面试", "上岸"], "score": 7},
    "省钱免费": {"keywords": ["free", "alternative", "省钱", "免费", "替代", "open-source"], "score": 6},
    "搞钱变现": {"keywords": ["money", "赚钱", "搞钱", "副业", "变现", "monetize"], "score": 6},
    "大厂干货": {"keywords": ["google", "microsoft", "openai", "meta", "nvidia", "deepseek", "claude"], "score": 5},
    "AI相关": {"keywords": ["ai", "llm", "gpt", "chatgpt", "agent", "langchain", "rag"], "score": 3},
    "直接能用": {"keywords": ["web", "online", "saas", "app", "gui", "extension", "browser"], "score": 2},
    "纯技术": {"keywords": ["driver", "kernel", "compiler", "benchmark", "kubernetes"], "score": -5},
}

CN_CARDS = [
    {"keys": ["selfhosted", "self-host"], "title": "可以自己搭建的免费软件合集",
     "points": ["收集几百个开源软件，自己部署就能用", "替代网盘、笔记、密码管理器等付费服务", "数据自己掌控，不用交会员费"]},
    {"keys": ["agent", "automat", "workflow"], "title": "自动化工具 / AI 智能体",
     "points": ["按你的指令自动跑流程、调工具", "自动填表、爬数据、发消息", "省下重复劳动，专注更重要的事"]},
    {"keys": ["job", "career", "resume", "interview"], "title": "求职面试工具",
     "points": ["简历优化、面试准备、求职攻略合集", "涵盖各公司面经和技术准备", "找工作、跳槽的人可以参考"]},
    {"keys": ["algorithm", "algorithms"], "title": "算法学习工具",
     "points": ["学习常见算法和数据结构的免费资源", "带代码实现和详细讲解，边学边练", "准备面试、提升编程功底的人适合"]},
    {"keys": ["note", "notes", "obsidian", "markdown"], "title": "笔记 / 写作工具",
     "points": ["帮你记笔记、写文档、整理知识", "支持本地保存、双向链接", "数据自己留着，不怕平台跑路"]},
    {"keys": ["pdf"], "title": "PDF 处理工具",
     "points": ["合并、拆分、压缩、转换 PDF", "不用开会员就能处理各种 PDF", "经常和 PDF 打交道的人能省不少钱"]},
    {"keys": ["ocr", "recogni"], "title": "文字识别（OCR）工具",
     "points": ["把图片里的文字自动提取出来", "截图、扫描件一键变成可编辑文字", "不用手动抄写，省时省力"]},
    {"keys": ["image", "photo", "diffusion", "stable diffusion"], "title": "AI 绘画 / 图片处理工具",
     "points": ["生成或处理图片的免费工具", "文生图、改图、抠图都能做", "省掉付费软件，自己做封面和素材"]},
    {"keys": ["video"], "title": "视频处理工具",
     "points": ["剪辑、压制、下载、处理视频", "不用开剪映会员也能剪视频", "做短视频和内容的人能用上"]},
    {"keys": ["password", "vault", "secret"], "title": "密码管理器",
     "points": ["把账号密码加密存好", "一个主密码管所有账号", "跨设备同步，不怕密码泄漏"]},
    {"keys": ["file", "sync", "网盘"], "title": "文件同步 / 网盘工具",
     "points": ["自己搭的网盘，文件不用存别人那", "多设备同步、分享链接", "不想给网盘交会员费的人适合"]},
    {"keys": ["chatbot", "chat", "llm", "gpt", "chatgpt", "大模型"], "title": "AI 对话助手",
     "points": ["自己部署的 AI 对话工具", "数据留在自己手里，不用上传", "问答、写稿、总结，不用给大厂交钱"]},
    {"keys": ["download", "youtube", "bilibili"], "title": "下载工具",
     "points": ["从各平台下载视频、音频、文件", "一键保存想保留的在线内容", "看到好视频随时存下来"]},
    {"keys": ["blog", "cms", "wiki", "博客", "建站"], "title": "建站 / 博客系统",
     "points": ["搭个人网站、博客、知识库", "写文章、发内容，数据自己存", "想有自己的地盘、不被平台绑的人"]},
    {"keys": ["database", "db"], "title": "数据库工具",
     "points": ["存数据、管数据的免费引擎", "替代付费数据库，自己部署更放心", "做项目、要存数据的人能用"]},
    {"keys": ["monitor", "监控"], "title": "数据看板 / 监控工具",
     "points": ["把各种数据画成图表", "服务器、业务指标一眼看清", "随时盯数据，不用付费买监控"]},
]

# ==================== 核心改进：优化排版 ====================

def get_category(repo):
    """返回项目命中的分类标题；没命中返回项目名"""
    desc = (repo.get("description") or "").lower()
    topics = [t.lower() for t in repo.get("topics", [])]
    name = (repo.get("name") or "").lower()
    blob = f"{name} {desc} {' '.join(topics)}"
    for card in CN_CARDS:
        if any(k in blob for k in card["keys"]):
            return card["title"]
    return None


def translate_text(text):
    """英文描述→中文（Google 免费端点，失败留原文）"""
    if not text:
        return text
    if any("\u4e00" <= ch <= "\u9fff" for ch in text):
        return text
    if text in _TR_CACHE:
        return _TR_CACHE[text]
    out = text
    try:
        r = requests.get(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": "auto", "tl": "zh-CN", "dt": "t", "q": text[:1200]},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=6,
        )
        if r.status_code == 200:
            data = r.json()
            s = "".join(seg[0] for seg in data[0] if seg and seg[0]).strip()
            if s:
                out = s
    except Exception:
        pass
    if out == text:
        try:
            import html as _html
            r = requests.get(
                "https://api.mymemory.translated.net/get",
                params={"q": text[:800], "langpair": "en|zh-CN"},
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=12,
            )
            if r.status_code == 200:
                s = (_html.unescape((r.json().get("responseData") or {}).get("translatedText") or "")).strip()
                if s:
                    out = s
        except Exception:
            pass
    # 机翻常见词修正（AI 语境）
    for a, b in (("代理工程平台", "AI 智能体开发平台"), ("用户友好的", "好上手的"), ("代理", "智能体")):
        out = out.replace(a, b)
    _TR_CACHE[text] = out
    return out


_TR_CACHE = {}


def _fresh(pushed_at):
    """最近更新时间说人话"""
    try:
        from datetime import datetime, timezone
        t = datetime.fromisoformat(pushed_at.replace("Z", "+00:00"))
        days = (datetime.now(timezone.utc) - t).days
        if days <= 1:
            return "今天还在更新"
        if days <= 7:
            return f"{days} 天前更新"
        if days <= 60:
            return f"{days} 天前更新"
        if days <= 365:
            return f"{days//30} 个月没动（慎用）"
        return "一年多没动（慎用）"
    except Exception:
        return ""


def build_cn_card(repo, idx=None):
    """中文项目卡片：一句人话说明 + 真实数据 + 链接"""
    desc = (repo.get("description") or "").lower()
    topics = [t.lower() for t in repo.get("topics", [])]
    name = (repo.get("name") or "").lower()
    blob = f"{name} {desc} {' '.join(topics)}"
    stars = repo.get("stargazers_count", 0)
    stars_k = f"{stars/1000:.1f}K" if stars >= 1000 else str(stars)
    lang = repo.get("language") or "多语言"
    repo_name = repo.get("full_name") or repo.get("name", "")

    title = None
    for card in CN_CARDS:
        if any(k in blob for k in card["keys"]):
            title = card["title"]
            break

    # 一句话说明：把项目自己的英文描述翻成中文，不编造
    one = ""
    if repo.get("description"):
        one = translate_text(repo["description"].strip())
        one = one.strip()
        if len(one) > 120:
            one = one[:120].rstrip() + "…"
    if not one:
        one = title or "详见项目主页 README"

    fresh = _fresh(repo.get("pushed_at") or "")
    meta = f"⭐ {stars_k} 星 · {lang}"
    if fresh:
        meta += f" · {fresh}"

    url = repo.get("html_url", "")
    head = f"【{idx}】📌 {repo_name}" if idx else f"📌 {repo_name}"

    lines = [
        head,
        "",
        f"💡 这啥意思：{one}",
        "",
        meta,
        f"🔗 {url}",
        "",
        "————————————",
        "",
    ]
    return "\n".join(lines)


def build_message(items, recommends):
    """更好的整体排版：标题 + 空行 + 逐个项目 + 空行 + 推荐"""
    lines = [
        "📬 今日 GitHub 开源项目推荐",
        "",
        f"共 {len(items)} 个精选项目",
        "",
        "=" * 30,
        "",
    ]

    for i, item in enumerate(items, 1):
        lines.append(build_cn_card(item, i))

    if recommends:
        lines.append("")
        lines.append("📝 推荐写公众号文章：")
        lines.append("")
        for i, r in enumerate(recommends, 1):
            lines.append(f"{i}. {r['name']}")
            lines.append(f"   {r['title']}")
            lines.append(f"   {r['url']}")
            lines.append("")

    lines.append("— End —")
    lines.append("")
    lines.append("明早8点见 👋")

    return "每日 GitHub 推荐", "\n".join(lines)


# ==================== 以下保持原逻辑，只改排版 ====================

def load_history():
    try:
        if os.path.exists(HISTORY_FILE):
            with open(HISTORY_FILE, encoding="utf-8") as f:
                return json.load(f)
    except: pass
    return []

def save_history(names):
    history = load_history()
    cutoff = (today - timedelta(days=7)).strftime("%Y-%m-%d")
    history = [h for h in history if h.get("date", "") > cutoff]
    for n in names:
        history.append({"name": n, "date": today.strftime("%Y-%m-%d")})
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)

def get_seen_names():
    history = load_history()
    cutoff = (today - timedelta(days=7)).strftime("%Y-%m-%d")
    return {h["name"] for h in history if h.get("date", "") > cutoff}

def load_hot_rotation():
    try:
        if os.path.exists(HOT_FILE):
            with open(HOT_FILE, encoding="utf-8") as f:
                return json.load(f)
    except: pass
    return {"week": "", "pushed": []}

def save_hot_rotation(state):
    with open(HOT_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

def search_github(query, per_page=10):
    url = f"https://api.github.com/search/repositories?q={requests.utils.quote(query)}&sort=stars&order=desc&per_page={per_page}"
    for attempt in range(3):
        try:
            r = requests.get(url, headers=HEADERS, timeout=15)
            if r.status_code == 200:
                return r.json().get("items", [])
            elif r.status_code == 403:
                time.sleep(60)
                continue
        except: pass
    return []

def fetch_trending(limit=10):
    """抓 GitHub Trending 今日榜作为兜底（不需要 token / API 配额）。"""
    url = "https://github.com/trending?since=daily"
    # Trending 页面里混着 /sponsors/xxx、/login、/features 等非仓库路径，必须白名单过滤
    NON_REPO_OWNERS = {"sponsors", "login", "features", "topics", "collections",
                       "trending", "events", "marketplace", "settings", "notifications",
                       "orgs", "users", "explore", "about", "pricing", "search"}
    try:
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0.0.0"}, timeout=15)
        if r.status_code != 200:
            print("Trending 抓取失败:", r.status_code)
            return []
        text = r.text
        blocks = re.findall(r'<article class="Box-row[^"]*".*?</article>', text, re.DOTALL)
        repos = []
        for b in blocks[:limit]:
            m = re.search(r'href="/([^/"]+/[^/"]+)"', b)
            if not m:
                continue
            full_name = m.group(1)
            # 只认 真正的 owner/repo：owner 不能是站点保留路径，repo 段不能带子路径特征
            if full_name.count("/") != 1:
                continue
            owner, _, repo_seg = full_name.partition("/")
            if owner.lower() in NON_REPO_OWNERS or not repo_seg:
                continue
            if repo_seg.lower() in {"sponsors", "join", "orgs", "organizations"}:
                continue
            mdesc = re.search(r'<p class="col-9[^"]*"[^>]*>\s*(.*?)\s*</p>', b, re.DOTALL)
            desc = ""
            if mdesc:
                desc = re.sub(r"<[^>]+>", "", mdesc.group(1)).strip()
            mstars = re.search(r'href="[^"]*stargazers[^"]*".*?([\d,.kK]+)\s*</a>', b, re.DOTALL)
            stars = 0
            if mstars:
                s = mstars.group(1).strip().replace(",", "").replace(" ", "")
                try:
                    stars = int(float(s.replace("k", "")) * 1000) if s.lower().endswith("k") else int(s)
                except:
                    stars = 0
            mlang = re.search(r'<span itemprop="programmingLanguage">([^<]+)</span>', b)
            lang = mlang.group(1).strip() if mlang else ""
            # 没有星数说明没解析出来，跳过（宁缺毋滥）
            if stars <= 0:
                continue
            repos.append({
                "full_name": full_name,
                "name": full_name.split("/")[1],
                "description": desc,
                "stargazers_count": stars,
                "language": lang,
                "topics": [],
                "html_url": f"https://github.com/{full_name}",
            })
        print(f"Trending 兜底抓到 {len(repos)} 个项目")
        return repos
    except Exception as e:
        print("Trending 抓取失败:", e)
        return []

def is_noise(repo):
    """滤掉跟老贾受众（想0成本玩AI的人）无关的项目：教材、课程、awesome清单、赞助页、镜像站。
    判据是仓库名/描述/owner 的强特征词，命中即丢，宁缺毋滥。"""
    name = (repo.get("name") or "").lower()
    owner = (repo.get("full_name") or "").split("/")[0].lower()
    desc = (repo.get("description") or "").lower()
    blob = f"{name} {desc}"

    NOISE = [
        # 教材 / 课程 / 教程类
        "textbook", "coursebook", "curriculum", "syllabus", "lecture", "course",
        "tutorial", "教程", "教材", "课程", "课件", "习题",
        "for-beginners", "beginners", "learning", "learn-", "100-days", "bootcamp",
        "awesome", "cheatsheet", "cheat-sheet", "interview", "roadmap",
        "road-map", "book", "books", "notes", "note-taking", "study",
        "sponsor", "sponsors", "mirror", "-ghproxy", "gh-proxy",
    ]
    for k in NOISE:
        if k in name or k in desc:
            return True

    # owner 是 sponsors/组织大账号，且没描述 → 基本是页面不是项目
    if owner in {"sponsors", "awesome"} and not repo.get("description"):
        return True

    # 没有任何描述且不是 Star 很高的老牌项目 → 信息不足，不推
    if not repo.get("description") and repo.get("stargazers_count", 0) < 5000:
        return True

    return False


def score_repo(repo):
    if is_noise(repo):
        return -999
    score = 0
    stars = repo["stargazers_count"]
    topics = repo.get("topics", [])
    desc = (repo.get("description") or "").lower()
    name = (repo.get("name") or "").lower()

    if stars >= 10000: score += 5
    elif stars >= 5000: score += 4
    elif stars >= 1000: score += 3
    elif stars >= 500: score += 2
    else: score += 1

    for pname, p in PATTERNS.items():
        if any(k in desc or k in topics or k in name for k in p["keywords"]):
            score += p["score"]

    lang = repo.get("language") or ""
    if lang.lower() in ("python", "javascript", "typescript", "shell"): score += 1
    elif lang.lower() in ("c++", "c", "java", "rust", "go"): score -= 1

    return score

def get_hot_pool():
    WEEK_MONDAY = (today - timedelta(days=today.weekday())).strftime("%Y-%m-%d")
    items = search_github(f"stars:>300 pushed:>{WEEK_MONDAY}", per_page=10)
    return items[:10]

def pick_hot(hot_pool, rotation, count=2):
    pushed = set(rotation.get("pushed", []))
    fresh = [r for r in hot_pool if r["full_name"] not in pushed]
    chosen = fresh[:count]
    for r in chosen:
        pushed.add(r["full_name"])
    rotation["pushed"] = list(pushed)
    rotation["updated"] = today.strftime("%Y-%m-%d")
    return chosen, rotation

MARKER_FILE = os.path.join(BASE, "push_marker.json")

def _git(*args):
    try:
        subprocess.run(["git", "-C", BASE] + list(args), check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    except Exception:
        pass

def load_marker():
    try:
        if os.path.exists(MARKER_FILE):
            with open(MARKER_FILE, encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    try:
        subprocess.run(["git", "-C", BASE, "fetch", "origin", "main"],
                       check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        out = subprocess.run(["git", "-C", BASE, "show", "origin/main:push_marker.json"],
                             check=False, capture_output=True, timeout=20)
        if out.returncode == 0 and out.stdout:
            return json.loads(out.stdout.decode("utf-8"))
    except Exception:
        pass
    return {}

def save_marker(kind):
    try:
        m = load_marker()
        m[kind] = today.strftime("%Y-%m-%d")
        with open(MARKER_FILE, "w", encoding="utf-8") as f:
            json.dump(m, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"marker 写入失败: {e}")

def already_pushed(kind):
    return load_marker().get(kind) == today.strftime("%Y-%m-%d")

def commit_marker():
    try:
        _git("add", "push_marker.json")
        _git("commit", "-m", f"chore: push marker {today.strftime('%Y-%m-%d')}")
        _git("push")
        print("marker 已提交到远端")
    except Exception:
        pass

def send_wechat(title, content):
    if not SENDKEY:
        print("SENDKEY 未设定，跳过推送")
        return False
    url = f"https://sctapi.ftqq.com/{SENDKEY}.send"
    try:
        r = requests.post(url, data={"title": title, "desp": content}, timeout=10)
        print("推送结果:", r.text[:200])
        try:
            ok = r.json().get("code") == 0
        except Exception:
            ok = r.status_code == 200
        if ok:
            save_marker("topics")
            commit_marker()
        return ok
    except Exception as e:
        print("推送失败:", e)
        return False

def main():
    dry_run = "--dry-run" in sys.argv
    print(f"GitHub 项目推荐 ({today.strftime('%Y-%m-%d')})...")

    if not dry_run and already_pushed("topics"):
        print(f"今天 ({today.strftime('%Y-%m-%d')}) 已推送过 GitHub 项目，跳过（防止本机+云端重复）")
        return

    queries = [
        f"job OR career OR resume OR interview stars:>300 pushed:>{DATE_30D}",
        f"alternative OR self-hosted OR free stars:>500 pushed:>{DATE_7D}",
        f"money OR monetize OR automation OR agent stars:>500 pushed:>{DATE_7D}",
        f"stars:>800 pushed:>{DATE_7D}",
        f"topic:ai stars:>300 pushed:>{DATE_7D}",
        f"notes OR docs OR markdown OR writing stars:>500 pushed:>{DATE_7D}",
        f"image OR video OR design OR pdf stars:>500 pushed:>{DATE_7D}",
    ]
    all_repos = []
    if not GH_TOKEN:
        # 没配 token：GitHub Search API 限流很紧（未认证 10次/分），只跑 2 个最有效的查询，
        # 再用 Trending 兜底补量。宁可少而准，不要凑数。
        print("未配置 GH_TOKEN，走免 token 模式（精简查询 + Trending 兜底）")
        for q in [f"topic:ai stars:>400 pushed:>{DATE_7D}",
                  f"alternative OR self-hosted stars:>800 pushed:>{DATE_7D}"]:
            try:
                all_repos.extend(search_github(q, per_page=20))
            except Exception as e:
                print(f"搜索失败(免token): {str(e)[:60]}")
            time.sleep(3.0)
        all_repos.extend(fetch_trending())
    else:
        for q in queries:
            all_repos.extend(search_github(q, per_page=15))
            time.sleep(0.5)
            seen = set()
            unique = [r for r in all_repos if not (r["full_name"] in seen or seen.add(r["full_name"]))]
            if len(unique) >= 40:
                break
        if len(all_repos) < 5:
            print("搜索池不足，补充 GitHub Trending 兜底")
            all_repos.extend(fetch_trending())

    hot_pool = []
    if GH_TOKEN:
        hot_pool = get_hot_pool()
    rotation = load_hot_rotation()
    if rotation.get("week") != WEEK_MONDAY or len(rotation.get("pushed", [])) >= 10:
        rotation = {"week": WEEK_MONDAY, "pushed": []}
    hot_chosen, rotation = pick_hot(hot_pool, rotation, count=3)

    hot_names = {r["full_name"] for r in hot_chosen}
    scored = []
    seen = get_seen_names() | hot_names
    for r in all_repos:
        if r["full_name"] in seen: continue
        s = score_repo(r) + random.uniform(0, 0.3)
        scored.append((s, r))
    scored.sort(key=lambda x: x[0], reverse=True)

    # 分类去重后选取，保证每个分类只出现一次（先取分数高的，再补热门）
    seen_names = set()
    used_cats = set()
    all_items = []
    candidates = [r for _, r in scored] + hot_chosen
    # 10/12 老贾定：每天推 5 个（原来 6 个上限 / 只标 2 个推荐）
    for r in candidates:
        if len(all_items) >= 5:
            break
        if not r.get("full_name") or r["full_name"] in seen_names:
            continue
        cat = get_category(r) or r.get("name", "")
        if cat in used_cats:
            continue
        used_cats.add(cat)
        seen_names.add(r["full_name"])
        all_items.append(r)

    # 10/12 老贾定：5 个全部列入推荐（小叮当自己总结完给老贾，不让老贾挑）
    recommends = []
    for r in all_items:
        if len(recommends) >= 5:
            break
        card_title = get_category(r) or r.get("name", "")
        recommends.append({"name": r["full_name"], "title": card_title, "url": r.get("html_url", "")})

    # 保存状态
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump({
            "projects": [{
                "name": r["full_name"], "stars": r.get("stargazers_count", 0),
                "lang": r.get("language", ""), "description": r.get("description", ""),
                "url": r.get("html_url", ""),
            } for r in all_items],
            "date": today.strftime("%Y-%m-%d"),
        }, f, ensure_ascii=False, indent=2)

    title, content = build_message(all_items, recommends)
    print("\n========== 推送预览 ==========")
    print(content)
    print("==============================")

    if dry_run:
        print("[dry-run] 跳过推送")
    else:
        send_wechat(title, content)
        save_history(list(seen_names))
        save_hot_rotation(rotation)
        print(f"推送完成：{len(all_items)} 个项目")

if __name__ == "__main__":
    main()
