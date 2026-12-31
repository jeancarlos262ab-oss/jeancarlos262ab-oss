"""Genera los SVG del perfil. Las estadísticas salen de la API de GitHub (necesita GITHUB_TOKEN)."""
import base64, datetime as dt, hashlib, io, json, os, re, urllib.request
from pathlib import Path
from xml.sax.saxutils import escape
from xml.dom import minidom

USER = "jeancarlos262ab-oss"
ROOT = Path(__file__).parent
OUT = ROOT / "assets"
TOKEN = os.environ.get("GITHUB_TOKEN")
# Mismos tonos que el portafolio (styles.css), en claro y oscuro.
THEMES = {
    "light": {"RED": "#0a0a0a", "DIM": "#e5e5e5", "BG": "#ffffff", "FG": "#0a0a0a", "MUTED": "#737373"},
    "dark": {"RED": "#fafafa", "DIM": "#2a2a2a", "BG": "#121212", "FG": "#fafafa", "MUTED": "#a1a1a1"},
}
THEME = "dark"
RED, DIM, BG, FG, MUTED = THEMES[THEME].values()  # RED = color de acento
W = 840

def text(x, y, s, size=14, fill=None, extra=""):
    fill = fill or FG
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" {extra}>{escape(str(s))}</text>'

# Secuencia común: cada imagen entra según su posición en el README y sale en el mismo orden.
CYCLE, EXIT, MOVE = 14000, 10500, 600  # milisegundos
START = {"header": 0, "about": 400, "stack": 800, "stats": 1200,
         "card-abordo": 1600, "card-arcus": 1600, "card-glifo": 1900, "card-kairo": 1900,
         "card-finkaan": 2200, "card-syncwellth": 2200, "contact": 2500, "footer": 2700}

HIDDEN = {"slide": "translateX(900px)", "pop": "scale(0)", "grow": "scaleY(0)"}

def pieces(name, body):
    """Divide el SVG en piezas (tipo de transición, contenido), en orden de aparición."""
    nodes = minidom.parseString(f"<r>{body}</r>").documentElement.childNodes
    if name.startswith(("card-", "contact-")):
        return [("pop", "".join(n.toxml() for n in nodes))]
    out, squares = [], []  # los cuadritos (retrato y footer) se agrupan para que sea ligero
    for n in nodes:
        xml = n.toxml()
        if name in ("header", "footer") and n.tagName == "rect" and float(n.getAttribute("width")) <= 11:
            squares.append(xml)
            continue
        mark = re.search(r'data-(pop|slide|grow)=', xml)
        if name == "stats" and mark:
            kind = mark[1]
        elif n.tagName == "path":
            kind = "grow"
        elif name == "stack" and n.getElementsByTagName("image"):
            kind = "pop"
        else:
            kind = "slide"
        out.append((kind, xml))
    size = max(1, -(-len(squares) // 8))
    out += [("grow" if name == "header" else "pop", "".join(squares[i:i + size])) for i in range(0, len(squares), size)]
    return out

def animate(name, h, body):
    """Mismas transiciones de las gráficas, encadenadas de arriba hacia abajo."""
    items = pieces(name, body)
    clean = r' (?:class="[pb]"|data-(?:pop|slide|grow)="\d+"|style="animation-delay:\d+ms")'
    start = START["contact" if name.startswith("contact-") else name]
    step = min(90, 600 // max(1, len(items)))
    pct = lambda ms: f"{ms * 100 / CYCLE:.2f}%"
    css = f".a{{animation:{CYCLE}ms infinite both;transform-box:fill-box;transform-origin:center}}.grow{{transform-origin:bottom}}"
    out, done = "", set()
    for i, (kind, xml) in enumerate(items):
        t = start + i * step
        end = EXIT + t * 7 // 10
        key = f"{kind}{t}"
        if key not in done:
            done.add(key)
            css += (f".{key}{{animation-name:{key}}}@keyframes {key}{{"
                    f"0%,{pct(t)}{{transform:{HIDDEN[kind]};animation-timing-function:cubic-bezier(.22,1,.36,1)}}"
                    f"{pct(t + MOVE)},{pct(end)}{{transform:none;animation-timing-function:cubic-bezier(.64,0,.78,0)}}"
                    f"{pct(end + MOVE)},100%{{transform:{HIDDEN[kind]}}}}}")
        out += f'<g class="a {"grow " if kind == "grow" else ""}{key}">{re.sub(clean, "", xml)}</g>'
    return css + "@media(prefers-reduced-motion:reduce){.a{animation:none}}", out

def svg(name, h, body, w=W):
    css, body = animate(name, h, body)
    css = "text{font-family:Geist,-apple-system,Segoe UI,Helvetica,Arial,sans-serif}" + css
    (OUT / f"{name}-{THEME}.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
        f'<style>{css}</style>{body}</svg>', encoding="utf-8")

def heading(title, command):
    return f'<g data-slide="200"><rect x="24" y="22" width="10" height="10" fill="{RED}"/>' + text(42, 32, title, 15, FG, 'font-weight="700"') + text(52 + len(title) * 9, 32, command, 13, MUTED, 'style="font-family:ui-monospace,Menlo,Consolas,monospace"') + "</g>"

def get(url, data=None):
    headers = {"User-Agent": USER}
    if TOKEN and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {TOKEN}"
    with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=30) as r:
        return r.read()

def portrait(x, y, size):
    """Retrato en cuadros rojos: usa assets/foto.(png|jpg) o, si no hay, tu avatar de GitHub."""
    local = next((p for p in (OUT / "foto.png", OUT / "foto.jpg") if p.exists()), None)
    try:
        from PIL import Image, ImageOps
        src = local or io.BytesIO(get(f"https://github.com/{USER}.png?size=400"))
        img = Image.open(src).convert("RGBA")
        try:  # quita el fondo de la foto
            from rembg import new_session, remove
            img = remove(img, session=new_session("u2net_human_seg"))
        except Exception as e:
            print("No se pudo quitar el fondo:", e)
        base = Image.new("RGBA", img.size, "black")
        base.alpha_composite(img)
        n = 44
        a = ImageOps.fit(img.getchannel("A"), (n, n))
        mask = a.point(lambda p: 255 if p > 127 else 0)
        g = ImageOps.autocontrast(ImageOps.fit(base.convert("L"), (n, n)), mask=mask)
    except Exception as e:
        print("Sin retrato:", e)
        return ""
    s = size / n
    return "".join(
        f'<rect class="p" style="animation-delay:{j*25}ms" x="{x+i*s:.1f}" y="{y+j*s:.1f}" width="{s-1:.1f}" height="{s-1:.1f}" fill="{RED}" fill-opacity="{0.2 + 0.8 * (v if THEME == 'dark' else 255 - v)/255:.2f}"/>'
        for j in range(n) for i in range(n) for v in [g.getpixel((i, j))] if mask.getpixel((i, j)))

NAME_ASCII = """\
     ██╗███████╗ █████╗ ███╗   ██╗     ██████╗
     ██║██╔════╝██╔══██╗████╗  ██║    ██╔════╝
     ██║█████╗  ███████║██╔██╗ ██║    ██║
██   ██║██╔══╝  ██╔══██║██║╚██╗██║    ██║
╚█████╔╝███████╗██║  ██║██║ ╚████║    ╚██████╗██╗
 ╚════╝ ╚══════╝╚═╝  ╚═╝╚═╝  ╚═══╝     ╚═════╝╚═╝"""

def ascii_art(x, y, cw=8, ch=14):
    """Dibuja el arte ASCII con figuras, para que se vea igual con cualquier fuente."""
    ends = {"═": "lr", "║": "ud", "╔": "rd", "╗": "ld", "╚": "ur", "╝": "ul"}
    blocks, lines = "", ""
    for row, line in enumerate(NAME_ASCII.split("\n")):
        for col, c in enumerate(line):
            px, py = x + col * cw, y + row * ch
            if c == "█":
                blocks += f"M{px} {py}h{cw + .3}v{ch + .3}h-{cw + .3}z"
            elif c in ends:
                mx, my = px + cw / 2, py + ch / 2
                to = {"l": (px, my), "r": (px + cw, my), "u": (mx, py), "d": (mx, py + ch)}
                lines += "".join(f"M{mx} {my}L{to[d][0]} {to[d][1]}" for d in ends[c])
    return f'<g class="p"><path d="{blocks}" fill="{RED}"/><path d="{lines}" stroke="{MUTED}" stroke-width="1.5" fill="none"/></g>'

def header():
    body = ascii_art(24, 40, 11, 19) + portrait(636, 24, 176)
    body += text(24, 182, "Full-stack developer who builds complete products", 15)
    body += f'<rect x="24" y="196" width="8" height="8" fill="{RED}"/>' + text(40, 204, "Computer Science Engineering, BUAP", 13, MUTED)
    svg("header", 224, body)

def about():
    log = [("sep 2026", "3rd place at FEPRO 2026 with Dacty (sign language translator)"),
           ("nov 2025", "national finalist, Banxico SPEI Hackathon with BEXI"),
           ("feb 2025", "top 5% at the International Science Contest, Tec de Monterrey"),
           ("jan 2025", "1st place at CECyTE Puebla science fair with SyncWellth")]
    body = heading("about", "git log --graph") + f'<path d="M31 72V{66+(len(log)-1)*34}" stroke="{RED}" stroke-width="2"/>'
    for i, (date, msg) in enumerate(log):
        y = 66 + i * 34
        sha = hashlib.sha1(msg.encode()).hexdigest()[:7]
        row = f'<rect x="25" y="{y-6}" width="12" height="12" fill="{'none' if i == 0 else RED}" stroke="{RED}" stroke-width="2"/>'
        row += text(52, y + 4, sha, 12, RED) + text(118, y + 4, msg, 13) + text(816, y + 4, date, 11, MUTED, 'text-anchor="end"')
        body += f'<g class="p" style="animation-delay:{i*180}ms">{row}</g>'
    svg("about", 198, body)

def stack():
    icons = [("python", "Python"), ("java", "Java"), ("c", "C"), ("cplusplus", "C++"), ("typescript", "TypeScript"),
             ("javascript", "JavaScript"), ("dart", "Dart"), ("react", "React"), ("nextjs", "Next.js"), ("vite", "Vite"),
             ("astro", "Astro"), ("threejs", "Three.js"), ("d3js", "D3.js"), ("fastapi", "FastAPI"), ("flutter", "Flutter"),
             ("qt", "Qt Designer"), ("mysql", "MySQL"), ("postgresql", "PostgreSQL"), ("sqlite", "SQLite"), ("aws", "AWS")]
    body = heading("stack", f"ls ~/stack | wc -l  {len(icons)}")
    for i, (file, label) in enumerate(icons):
        s = (OUT / "icons" / f"{file}.svg").read_text()
        if file == "threejs" and THEME == "dark":
            s = s.replace("<svg", '<svg fill="#fff"', 1)
        for dark in ("#252f3e", "#000014", "#150426") if THEME == "dark" else ():
            s = s.replace(dark, "#fff")
        x, y = 24 + (i % 10) * 80, 56 + (i // 10) * 90
        uri = base64.b64encode(s.encode()).decode()
        name = text(x + 38, y + 60, label, 11, FG, 'text-anchor="middle"')
        body += f'<g class="p" style="animation-delay:{i*60}ms"><image x="{x+18}" y="{y}" width="40" height="40" href="data:image/svg+xml;base64,{uri}"/>{name}</g>'
    svg("stack", 236, body)

def stats():
    body = heading("stats", "gh api graphql")
    if not TOKEN:
        svg("stats", 90, body + text(24, 66, "Waiting for the first run of the GitHub Action.", 13, MUTED))
        return
    query = """query($u:String!){user(login:$u){
      repositories(first:100,ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC){totalCount nodes{stargazerCount
        languages(first:10){edges{size node{name}}}}}
      pullRequests{totalCount} issues{totalCount}
      contributionsCollection{totalCommitContributions contributionCalendar{totalContributions
        weeks{contributionDays{date contributionCount}}}}}}"""
    res = json.loads(get("https://api.github.com/graphql", json.dumps({"query": query, "variables": {"u": USER}}).encode()))
    if "errors" in res:
        raise SystemExit(res["errors"])
    u = res["data"]["user"]
    repos, cal = u["repositories"], u["contributionsCollection"]["contributionCalendar"]
    bars = [("commits (year)", u["contributionsCollection"]["totalCommitContributions"]), ("PRs", u["pullRequests"]["totalCount"]),
            ("issues", u["issues"]["totalCount"]), ("stars", sum(r["stargazerCount"] for r in repos["nodes"])), ("repos", repos["totalCount"])]
    top = max(v for _, v in bars) or 1
    t = 200  # milisegundo en que aparece la siguiente pieza
    for i, (label, v) in enumerate(bars):
        x, n = 30 + i * 100, max(1, round(v / top * 10)) if v else 0
        t += 250
        column = "".join(f'<rect x="{x}" y="{182-k*11}" width="56" height="9" fill="{RED}"/>' for k in range(n))
        if column:
            body += f'<g data-grow="{t}">{column}</g>'
        value = text(x + 28, 178 - n * 11, v, 13, FG, 'text-anchor="middle"')
        body += f'<g data-pop="{t}">{value}</g>' + text(x + 28, 210, label, 11, MUTED, 'text-anchor="middle"')
    langs = {}
    for r in repos["nodes"]:
        for e in r["languages"]["edges"]:
            langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
    total = sum(langs.values()) or 1
    for i, (name, size) in enumerate(sorted(langs.items(), key=lambda kv: -kv[1])[:6]):
        y, op = 70 + i * 26, 1 - i * 0.14
        row = f'<rect x="560" y="{y-10}" width="11" height="11" fill="{RED}" fill-opacity="{op:.2f}"/>'
        row += text(580, y, name, 12) + text(810, y, f"{size/total:.1%}", 12, MUTED, 'text-anchor="end"')
        t += 400
        body += f'<g data-slide="{t}">{row}</g>'
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    longest = run = 0
    for d in days:
        run = run + 1 if d["contributionCount"] else 0
        longest = max(longest, run)
    current = 0
    past = days if days[-1]["contributionCount"] else days[:-1]  # hoy aún no rompe la racha
    for d in reversed(past):
        if not d["contributionCount"]:
            break
        current += 1
    peak = max(d["contributionCount"] for d in days) or 1
    for wi, week in enumerate(cal["weeks"]):
        t += 40
        column = ""
        for d in week["contributionDays"]:
            row = (dt.date.fromisoformat(d["date"]).weekday() + 1) % 7
            c = d["contributionCount"]
            fill = RED if c else DIM
            op = 0.35 + 0.65 * min(1, c / peak * 2) if c else 0.55
            column += f'<rect x="{24+wi*11.6:.1f}" y="{250+row*11.6:.1f}" width="9.6" height="9.6" fill="{fill}" fill-opacity="{op:.2f}"/>'
        body += f'<g data-grow="{t}">{column}</g>'
    for x, v, label in [(660, cal["totalContributions"], "contributions this year"), (660, f"{current} day{'s' if current != 1 else ''}", "current streak"), (660, f"{longest} days", "longest streak")]:
        y = 264 + [ "contributions this year", "current streak", "longest streak"].index(label) * 34
        row = text(x, y, v, 16, RED, 'font-weight="700"') + text(x, y + 13, label, 10, MUTED)
        t += 300
        body += f'<g data-slide="{t}">{row}</g>'
    svg("stats", 364, body)

PROJECTS = [
 ("abordo", "Abordo", "Fare payments for public transport|with CoDi QR codes", "Flutter, AWS", "Abordo"),
 ("arcus", "Arcus", "Serverless AI review of pull|requests, commented on GitHub", "AWS Lambda, Bedrock", "Arcus"),
 ("glifo", "Glifo", "Cultural heritage digitization|with AI that runs 100% locally", "React, FastAPI", "Glifo"),
 ("kairo", "Kairo Lunar", "Frontend for a 3D visualizer|of the lunar south pole", "React, Three.js, D3.js", "KairoLunar"),
 ("finkaan", "FinKaan", "Gamified financial education|app for young people", "Flutter, Dart", "FinKaan"),
 ("syncwellth", "SyncWellth", "Medical records app that|connects patients and doctors", "Python, Qt, MySQL", "SyncWellth"),
]

def cards():
    for slug, name, desc, tech, _ in PROJECTS:
        body = f'<rect x="1" y="1" width="408" height="128" rx="10" fill="none" stroke="{DIM}" stroke-width="2"/>'
        body += text(20, 32, name, 16, RED, 'font-weight="700"')
        body += "".join(text(20, 58 + i * 18, line, 12) for i, line in enumerate(desc.split("|")))
        body += f'<rect x="20" y="104" width="8" height="8" fill="{RED}"/>' + text(36, 112, tech, 11, MUTED)
        body += "".join(f'<rect class="b" style="animation-delay:{k*250}ms" x="{358+k*12}" y="22" width="8" height="8" fill="{RED}"/>' for k in range(3))
        svg(f"card-{slug}", 130, body, 410)

def footer():
    body = text(24, 34, "$ git push origin main", 14, FG) + text(24, 56, "Writing objects: 100%, done.", 12, MUTED)
    body += "".join(f'<rect class="p" style="animation-delay:{i*60}ms" x="{24+i*14}" y="70" width="11" height="11" fill="{RED}"/>' for i in range(57))
    svg("footer", 100, body)

CONTACTS = [
    ("gmail", "Gmail", "mailto:jeancarlos262ab@gmail.com",
     "data:image/svg+xml;base64,PHN2ZyBmaWxsPSIjRUE0MzM1IiByb2xlPSJpbWciIHZpZXdCb3g9IjAgMCAyNCAyNCIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj48dGl0bGU+R21haWw8L3RpdGxlPjxwYXRoIGQ9Ik0yNCA1LjQ1N3YxMy45MDljMCAuOTA0LS43MzIgMS42MzYtMS42MzYgMS42MzZoLTMuODE5VjExLjczTDEyIDE2LjY0bC02LjU0NS00LjkxdjkuMjczSDEuNjM2QTEuNjM2IDEuNjM2IDAgMCAxIDAgMTkuMzY2VjUuNDU3YzAtMi4wMjMgMi4zMDktMy4xNzggMy45MjctMS45NjRMNS40NTUgNC42NCAxMiA5LjU0OGw2LjU0NS00LjkxIDEuNTI4LTEuMTQ1QzIxLjY5IDIuMjggMjQgMy40MzQgMjQgNS40NTd6Ii8+PC9zdmc+"),
    ("linkedin", "LinkedIn", "https://www.linkedin.com/in/jean-carlos-amado-barrales-bbb856397",
     "data:image/svg+xml;base64,PHN2ZyBmaWxsPSIjMEE2NkMyIiB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAxMjggMTI4Ij48cGF0aCBkPSJNMTE2IDNIMTJhOC45MSA4LjkxIDAgMDAtOSA4Ljh2MTA0LjQyYTguOTEgOC45MSAwIDAwOSA4Ljc4aDEwNGE4LjkzIDguOTMgMCAwMDktOC44MVYxMS43N0E4LjkzIDguOTMgMCAwMDExNiAzek0zOS4xNyAxMDdIMjEuMDZWNDguNzNoMTguMTF6bS05LTY2LjIxYTEwLjUgMTAuNSAwIDExMTAuNDktMTAuNSAxMC41IDEwLjUgMCAwMS0xMC41NCAxMC40OHpNMTA3IDEwN0g4OC44OVY3OC42NWMwLTYuNzUtLjEyLTE1LjQ0LTkuNDEtMTUuNDRzLTEwLjg3IDcuMzYtMTAuODcgMTVWMTA3SDUwLjUzVjQ4LjczaDE3LjM2djhoLjI0YzIuNDItNC41OCA4LjMyLTkuNDEgMTcuMTMtOS40MUMxMDMuNiA0Ny4yOCAxMDcgNTkuMzUgMTA3IDc1eiIvPjwvc3ZnPg=="),
    ("portfolio", "Portfolio", "https://jean-amado.vercel.app", None),  # icono: globo
]

def contacts():
    for slug, label, _, uri in CONTACTS:
        body = f'<rect x="1" y="1" width="148" height="42" rx="10" fill="none" stroke="{DIM}" stroke-width="2"/>'
        if uri:
            body += f'<image x="22" y="12" width="20" height="20" href="{uri}"/>'
        else:
            body += f'<path d="M23 22h18M32 13a9 9 0 1 0 0 18a9 9 0 1 0 0-18M32 13c-6 5-6 13 0 18c6-5 6-13 0-18" fill="none" stroke="{FG}" stroke-width="1.6"/>'
        body += text(54, 27, label, 14, FG, 'font-weight="700"')
        svg(f"contact-{slug}", 44, body, 150)

def readme():
    def img(n, alt, w="100%"):
        return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="assets/{n}-dark.svg">'
                f'<img src="assets/{n}-light.svg" width="{w}" alt="{alt}"></picture>')
    cards_md = "\n".join(f'<a href="https://github.com/{USER}/{repo}">{img("card-"+s, n, "49%")}</a>' for s, n, _, _, repo in PROJECTS)
    (ROOT / "README.md").write_text("\n\n".join([
        '<div align="center">',
        img("header", "Jean Carlos Amado Barrales, full-stack developer, Computer Science Engineering at BUAP"),
        img("about", "3rd place FEPRO 2026, Banxico national finalist, top 5% Tec de Monterrey, 1st place CECyTE Puebla"),
        img("stack", "Python, Java, C, C++, TypeScript, JavaScript, Dart, React, Next.js, Vite, Astro, Three.js, D3.js, FastAPI, Flutter, Qt, MySQL, PostgreSQL, SQLite, AWS"),
        img("stats", "GitHub statistics"),
        cards_md,
        "\n".join(f'<a href="{url}">{img("contact-" + slug, label, "150")}</a>' for slug, label, url, _ in CONTACTS),
        img("footer", "git push origin main"),
        "</div>"]) + "\n", encoding="utf-8")

for THEME, colors in THEMES.items():
    RED, DIM, BG, FG, MUTED = colors.values()
    for part in (header, about, stack, stats, cards, contacts, footer):
        part()
readme()
