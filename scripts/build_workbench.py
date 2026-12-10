"""把 <工作目录>/data/ 里 Monid 拉回来的 JSON 汇总成工作台。

用法：python3 scripts/build_workbench.py <工作目录>
会把 workbench/index.html 复制到 <工作目录>/workbench/，并生成同目录下的 data.js。

data/ 里的文件名约定（缺哪个就跳过哪个模块）：
  yt-search-*.json      YouTube 搜索结果
  tt-search-*.json      TikTok 搜索结果
  tt-tr-<视频id>.json   TikTok 字幕
  ch-videos-*.json      对标频道的视频列表（可以多个，按 id 去重）
  ch-tr-<视频id>.json   对标频道的字幕
  cmt-<视频id>.json     YouTube 评论
  rd-*.json             Reddit 帖子
  x-<用户名>.json       X 推文（按次付费）
  xhs-search-*.json     小红书笔记搜索（按次付费）
  runs.json             monid runs list -l 100 -j 的输出
  insights.json         Agent 写的结论、选题（格式见 SKILL.md）
"""
import datetime, glob, json, os, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')
D = os.path.join(WORK, 'data')
OUT = os.path.join(WORK, 'workbench')


def load(p):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def rows(o):
    """在返回结果里找第一个「字典列表」，兼容不同接口的外层包装。"""
    if isinstance(o, list) and o and isinstance(o[0], dict):
        return o
    if isinstance(o, dict):
        for v in o.values():
            r = rows(v)
            if r:
                return r
    return []


def text_of(p):
    d = load(p)
    if not isinstance(d, dict):
        return ''
    o = d.get('output', d)
    o = o.get('data', o) if isinstance(o, dict) else o
    return (o.get('text') or '') if isinstance(o, dict) else ''


def name_of(v):
    a = v.get('author')
    if isinstance(a, dict):
        return a.get('handle') or a.get('displayName') or ''
    c = v.get('channel')
    return (c.get('name') if isinstance(c, dict) else c) or a or ''


def files(pat):
    return sorted(glob.glob(os.path.join(D, pat)))


def tail(p, prefix):
    return os.path.basename(p)[len(prefix):-5]


def query_of(p, prefix):
    d = load(p)
    return (d.get('query') if isinstance(d, dict) else None) or tail(p, prefix)


# 赛道：YouTube + TikTok
yt = {}
for p in files('yt-search-*.json'):
    q = query_of(p, 'yt-search-')
    for v in rows(load(p)):
        yt[v.get('url')] = {'title': v.get('title'), 'ch': name_of(v), 'views': v.get('views') or 0,
                            'dur': v.get('durationSeconds'), 'date': (v.get('postedAt') or '')[:10],
                            'url': v.get('url'), 'q': q}
tt_open = {tail(p, 'tt-tr-'): text_of(p)[:300] for p in files('tt-tr-*.json')}
tt = {}
for p in files('tt-search-*.json'):
    q = query_of(p, 'tt-search-')
    for v in rows(load(p)):
        tt[v.get('url')] = {'text': (v.get('text') or '')[:160], 'author': name_of(v), 'views': v.get('views') or 0,
                            'likes': v.get('likes'), 'dur': v.get('durationSeconds'), 'url': v.get('url'),
                            'open': tt_open.get(str(v.get('id')), ''), 'q': q}

# 频道
ch_open = {tail(p, 'ch-tr-'): text_of(p)[:420] for p in files('ch-tr-*.json')}
vids = {}
for p in files('ch-videos-*.json'):
    for v in rows(load(p)):
        if v.get('id') and v.get('views') is not None and v.get('durationSeconds'):
            vids[v['id']] = {'id': v['id'], 'title': v.get('title') or '', 'views': v['views'], 'likes': v.get('likes'),
                             'comments': v.get('comments'), 'dur': v['durationSeconds'],
                             'date': (v.get('postedAt') or '')[:10], 'url': v.get('url'),
                             'open': ch_open.get(v['id'], '')}
ins = load(os.path.join(D, 'insights.json')) or {}
chi = ins.get('channel') or {}
handle = (chi.get('handle') or '').lstrip('@').lower()
videos = sorted(vids.values(), key=lambda v: -v['views'])
if handle:  # 补搜时会混进别人的视频，只留对标频道自己的
    own = []
    for p in files('ch-videos-*.json'):
        own += [v.get('id') for v in rows(load(p)) if handle in name_of(v).lower().replace(' ', '')]
    if own:
        videos = [v for v in videos if v['id'] in set(own)]

# 评论
comments = {}
for p in files('cmt-*.json'):
    cs = sorted(rows(load(p)), key=lambda c: -(c.get('likes') or 0))[:8]
    comments[tail(p, 'cmt-')] = [{'t': (c.get('text') or '')[:300], 'l': c.get('likes') or 0} for c in cs]

# Reddit
rd = []
for p in files('rd-*.json'):
    for x in rows(load(p)):
        if x.get('title'):
            rd.append({'sub': x.get('subreddit'), 'title': x.get('title'), 'likes': x.get('likes') or 0,
                       'comments': x.get('comments'), 'url': x.get('url')})

# X（按次付费）
xs = []
for p in files('x-*.json'):
    u = tail(p, 'x-')
    d = load(p) or {}
    o = d.get('output', d) if isinstance(d, dict) else d
    for t in rows(o):
        s = t.get('stats') or {}
        ts = t.get('created_at')
        xs.append({'u': u, 'text': (t.get('text') or '')[:280], 'views': s.get('views') or 0,
                   'likes': s.get('likes') or 0, 'reposts': s.get('reposts') or 0,
                   'date': datetime.date.fromtimestamp(ts).isoformat() if isinstance(ts, (int, float)) else str(ts or '')[:10],
                   'url': t.get('url')})

# 小红书（按次付费），兼容 AnyAPI 和 EveryInfra 两种返回格式
xhs = {}
for p in files('xhs-search-*.json'):
    q = query_of(p, 'xhs-search-')
    for n in rows(load(p)):
        nid = n.get('noteId') or n.get('id')
        if not nid:
            continue
        ts = n.get('createdUtc') or n.get('posted_at')
        xhs[nid] = {'title': (n.get('title') or n.get('description') or n.get('text') or '')[:80],
                    'author': n.get('authorNickname') or n.get('author_name') or '',
                    'likes': n.get('likeCount', n.get('like_count')) or 0,
                    'collects': n.get('collectCount', n.get('collect_count')) or 0,
                    'comments': n.get('commentCount', n.get('comment_count')) or 0,
                    'video': n.get('type') == 'video' or bool(n.get('is_video')),
                    'date': datetime.date.fromtimestamp(ts).isoformat() if isinstance(ts, (int, float)) else str(ts or '')[:10],
                    'url': n.get('url') or f'https://www.xiaohongshu.com/explore/{nid}', 'q': q}

# 调用账单
runs = []
for r in rows(load(os.path.join(D, 'runs.json'))):
    runs.append({'p': r.get('providerName') or r.get('provider'), 'e': r.get('endpoint'),
                 's': (r.get('providerResponse') or {}).get('httpStatus'),
                 'c': (r.get('cost') or {}).get('value', 0) or 0,
                 't': (r.get('createdAt') or '')[:19].replace('T', ' ')})

data = {'generated': datetime.date.today().isoformat(), 'insights': ins,
        'channel': {'name': chi.get('name'), 'handle': chi.get('handle'), 'subs': chi.get('subs'), 'videos': videos},
        'comments': comments, 'yt': list(yt.values()), 'tt': list(tt.values()), 'rd': rd, 'x': xs, 'xhs': list(xhs.values()), 'runs': runs}
s = json.dumps(data, ensure_ascii=False)
for bad in ('API_KEY', 'apiKey', 'callerId', 'ownerId'):
    assert bad not in s, f'输出里出现了 {bad}，检查一下 data/ 里的文件'

os.makedirs(OUT, exist_ok=True)
shutil.copy(os.path.join(ROOT, 'workbench', 'index.html'), os.path.join(OUT, 'index.html'))
with open(os.path.join(OUT, 'data.js'), 'w', encoding='utf-8') as f:
    f.write('window.DATA=' + s + ';')
print(f'工作台已生成：{OUT}/index.html')
print(f'频道视频 {len(videos)}｜评论 {len(comments)} 组｜YouTube {len(yt)}｜TikTok {len(tt)}｜Reddit {len(rd)}｜X {len(xs)}｜小红书 {len(xhs)}｜'
      f'调用 {len(runs)} 次，花费 ${sum(r["c"] for r in runs):.4f}')
