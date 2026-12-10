"""Build the Three Friends companion prototype from the manuscript.

Input:  ms.md (pandoc markdown of Three_Friends_1_October_Final_Revision.docx)
Output: site/ (static pages) and src/book_text.txt (the text Ask answers from)

Run:  python3 build_book.py
"""
import html, json, os, re, shutil, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "site")
SRC = os.path.join(HERE, "src")
MS = open(os.path.join(HERE, "source", "ms.md") if os.path.exists(os.path.join(HERE, "source", "ms.md")) else os.path.join(HERE, "ms.md"), encoding="utf-8").read()
LINES = MS.split("\n")
TITLE = "Three Friends, One Conversation"
SUB = "A Christian, a Muslim, and a Question about Jesus"
AUTHOR = "John Drummond Clark"
FEEDBACK_TO = "feedback@example.invalid"   # set the real address in site_config.json
CFG = os.path.join(HERE, "site_config.json")
if os.path.exists(CFG):
    FEEDBACK_TO = json.load(open(CFG)).get("feedback_to", FEEDBACK_TO)


def clean(s):
    return re.sub(r"[*\\]", "", s).strip()


# ------------------------------------------------------------- sections
contents = []
i = LINES.index("**CONTENTS**") + 1
while not LINES[i].startswith("**WHERE THE QUESTION"):
    if LINES[i].strip():
        contents.append(clean(LINES[i]))
    i += 1

starts = []
pos = i
for t in contents:
    for j in range(pos, len(LINES)):
        if clean(LINES[j]) == t:
            starts.append(j)
            pos = j + 1
            break
    else:
        raise SystemExit("heading not found: " + t)
starts.append(len(LINES))
raw = {t: "\n".join(LINES[starts[k] + 1:starts[k + 1]]) for k, t in enumerate(contents)}


def slug(t):
    m = re.match(r"CHAPTER (\d+)", t)
    if m:
        return "chapter-%02d" % int(m.group(1))
    return re.sub(r"[^a-z0-9]+", "-", t.lower().replace("’", "").replace("'", "")).strip("-")


def nice(t):
    """CHAPTER 3 --- Act II: THE FALL -> ('Chapter 3', 'The Fall', 'Act II')"""
    m = re.match(r"CHAPTER (\d+) --- (?:(Act [IVX]+): )?(.*)", t)
    if m:
        return "Chapter %s" % m.group(1), titlecase(m.group(3)), m.group(2)
    return None, titlecase(t), None


SMALL = {"a", "an", "and", "the", "of", "to", "in", "on", "at", "for", "from", "by", "with", "who", "but", "or"}


def titlecase(s):
    words = s.lower().split()
    out = []
    for k, w in enumerate(words):
        if k and w in SMALL:
            out.append(w)
        else:
            out.append(w[:1].upper() + w[1:])
    s = " ".join(out)
    return s.replace("God'S", "God's").replace("Won'T", "Won't").replace("Friend'S", "Friend's").replace("’S", "’s")


SKIP = {"NOTES", "PASSAGES CITED", "TALK ABOUT IT", "BIBLIOGRAPHY"}
READ = [t for t in contents if t not in SKIP]          # pages a reader moves through

# ------------------------------------------------------------- notes
notes = {}            # anchor id -> (phrase, html)
notes_by_phrase = {}  # (section, phrase) -> html
NOTE_RE = re.compile(r'^\*{0,2}(.+?)\*{0,2}, "\[\[(.+?)\]\{\.mark\}\]\(\\l\)":\s*(.*)$')
for para in raw["NOTES"].split("\n\n"):
    para = para.strip()
    m = NOTE_RE.match(para)
    if not m:
        continue
    sect, phrase, body = clean(m.group(1)), m.group(2), m.group(3)
    ids = re.findall(r"\[\**\[↑\]\{\.mark\}\**\]\(#(\w+)\)", body)
    body = re.sub(r"\s*\[\**\[↑\]\{\.mark\}\**\]\(#\w+\)", "", body).strip()
    body = re.sub(r"\[\]\{#\w+ \.anchor\}", "", body)
    body = re.sub(r"\[(\**)\[(.+?)\]\{\.mark\}(\**)\]\(\\l\)", r"\1\2\3", body)
    h = subprocess.run(["pandoc", "-f", "markdown", "-t", "html"], input=body, capture_output=True, text=True).stdout
    for nid in ids:
        notes[nid] = (clean(phrase), h)
    notes_by_phrase[(sect, clean(phrase))] = h

# ------------------------------------------------------------- talk about it
talk = {}
cur = None
for para in raw["TALK ABOUT IT"].split("\n\n"):
    p = para.strip()
    m = re.match(r"^\*\*Talk about it --- (.+?)\*\*$", p)
    if m:
        cur = m.group(1).strip()
        talk[cur] = []
    elif cur and re.match(r"^\d+\\?\.", p):
        talk[cur].append(re.sub(r"^\d+\\?\.\s*", "", p))


def talk_for(t):
    ch, name, _ = nice(t)
    return talk.get(ch) or talk.get(name) or talk.get(titlecase(t)) or []


# ------------------------------------------------------------- scripture links
BOOKS = ("Genesis|Exodus|Leviticus|Numbers|Deuteronomy|Joshua|Judges|Ruth|1 Samuel|2 Samuel|1 Kings|2 Kings|"
         "1 Chronicles|2 Chronicles|Ezra|Nehemiah|Esther|Job|Psalms?|Proverbs|Ecclesiastes|Song of Songs|Isaiah|"
         "Jeremiah|Lamentations|Ezekiel|Daniel|Hosea|Joel|Amos|Obadiah|Jonah|Micah|Nahum|Habakkuk|Zephaniah|"
         "Haggai|Zechariah|Malachi|Matthew|Mark|Luke|John|Acts|Romans|1 Corinthians|2 Corinthians|Galatians|"
         "Ephesians|Philippians|Colossians|1 Thessalonians|2 Thessalonians|1 Timothy|2 Timothy|Titus|Philemon|"
         "Hebrews|James|1 Peter|2 Peter|1 John|2 John|3 John|Jude|Revelation")
BIB = re.compile(r"\b(%s) (\d+):(\d+)(?:[–-](\d+))?" % BOOKS)
QUR = re.compile(r"\b(Surah|Quran|Qur’an|Q) (\d{1,3}):(\d{1,3})(?:[–-](\d{1,3}))?")


def link_scripture(h):
    parts = re.split(r"(<[^>]+>)", h)
    inside_a = False
    for k, p in enumerate(parts):
        if p.startswith("<"):
            if re.match(r"<a\b", p):
                inside_a = True
            elif p.startswith("</a"):
                inside_a = False
            continue
        if inside_a:
            continue
        p = BIB.sub(lambda m: '<a class="ref" href="https://www.biblegateway.com/passage/?search=%s&amp;version=NRSVA" target="_blank" rel="noopener">%s</a>'
                    % (m.group(0).replace(" ", "+").replace("–", "-"), m.group(0)), p)
        p = QUR.sub(lambda m: '<a class="ref" href="https://quran.com/%s/%s" target="_blank" rel="noopener">%s</a>'
                    % (m.group(2), m.group(3) + ("-" + m.group(4) if m.group(4) else ""), m.group(0)), p)
        parts[k] = p
    return "".join(parts)


# ------------------------------------------------------------- body
ANCHOR = re.compile(r"\[\]\{#(\w+) \.anchor\}\[(\**)\[(.+?)\]\{\.mark\}(\**)\]\(\\l\)")
REFLINE = re.compile(r"^(?:%s|Surah|Quran) \d+:\d+[\d:–\-, ]*(?:\(.*\))?$" % BOOKS)


def body_html(t, md):
    used = []

    def anc(m):
        nid, text = m.group(1), m.group(2) + m.group(3) + m.group(4)
        if nid in notes:
            used.append(nid)
            return '<a class="nref" href="#n-%s" data-n="%s">%s</a>' % (nid, nid, text)
        return text
    md = ANCHOR.sub(anc, md)
    md = re.sub(r"\[(\**)\[(.+?)\]\{\.mark\}(\**)\]\(\\l\)", r"\1\2\3", md)
    md = re.sub(r"\[\]\{#\w+ \.anchor\}", "", md)

    # split off the Watch list
    watch = []
    wm = re.search(r"\n(?:\*\*)?Watch:?(?:\*\*)?\s*\n", "\n" + md)
    if wm:
        tail = ("\n" + md)[wm.end():]
        md = ("\n" + md)[:wm.start()]
        for p in tail.split("\n\n"):
            p = p.strip()
            m = re.match(r"^(.+?) \(\[([^\]]+)\]\((https?://[^)]+)\)\)(.*)$", p)
            if m:
                watch.append((m.group(1).strip(), m.group(3), m.group(4).strip()))

    # scripture quotations: a paragraph followed by a reference line
    paras = md.split("\n\n")
    out = []
    for k, p in enumerate(paras):
        s = p.strip()
        if REFLINE.match(clean(s)) and out and not out[-1].startswith("::"):
            prev = out.pop()
            out.append('<blockquote class="scripture"><p>%s</p><cite>%s</cite></blockquote>' % (
                md_inline(prev), md_inline(s)))
            out[-1] = "::raw::" + out[-1]
        else:
            out.append(p)
    pieces = []
    for p in out:
        if p.startswith("::raw::"):
            pieces.append(p[7:])
        else:
            pieces.append(md_block(p))
    h = "\n".join(pieces)
    h = re.sub(r"<p><strong>At the Table</strong></p>", '<h2 id="at-the-table" class="table">At the Table</h2>', h)
    h = re.sub(r"<p><strong>([^<]{2,60})</strong></p>", r'<h2>\1</h2>', h)
    h = re.sub(r"<p><strong>\* \* \*</strong></p>", '<p class="sep">* * *</p>', h)
    h = re.sub(r'<a href="\\l">(.*?)</a>', r"\1", h)
    h = h.replace("<mark>", "").replace("</mark>", "")
    h = link_scripture(h)
    return h, used, watch


def md_block(p):
    if not p.strip():
        return ""
    return subprocess.run(["pandoc", "-f", "markdown", "-t", "html", "--wrap=none"], input=p, capture_output=True, text=True).stdout


def md_inline(p):
    h = md_block(p).strip()
    return re.sub(r"^<p>(.*)</p>$", r"\1", h, flags=re.S)


# ------------------------------------------------------------- page shell
FONTS = '<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,400;9..144,600&family=Spectral:ital,wght@0,400;0,600;1,400&display=swap" rel="stylesheet">'
CSS = """
:root{--ink:#1E2A38;--ink-soft:#5B6472;--parchment:#EAE4D6;--panel:#F7F3EA;--line:#D6CDB6;--river:#2F6B6E;--river-deep:#1F4B4D;--gold:#A9812F;--rubric:#8B3A2E}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--panel);color:var(--ink);font:18px/1.65 Spectral,Georgia,serif}
a{color:var(--river)}
header.top{background:var(--river-deep);color:#fff;padding:10px 18px;display:flex;flex-wrap:wrap;gap:6px 18px;align-items:center;font:500 14px/20px system-ui,-apple-system,sans-serif}
header.top a{color:#e6f1f2;text-decoration:none}
header.top a:hover{color:#fff;text-decoration:underline}
header.top .brand{font:600 17px Fraunces,Georgia,serif;color:#fff;margin-right:auto}
.proto{background:#f3e6c4;color:#5a4410;font:13px/1.4 system-ui,sans-serif;padding:6px 18px;text-align:center}
main{max-width:720px;margin:0 auto;padding:28px 20px 60px}
h1,h2,h3{font-family:Fraunces,Georgia,serif;font-weight:600;line-height:1.25}
h1{font-size:2rem;margin:.2em 0 .1em}
h2{font-size:1.3rem;margin:1.8em 0 .5em}
.kicker{font:600 13px/1 system-ui,sans-serif;letter-spacing:.08em;text-transform:uppercase;color:var(--gold)}
.subtitle{font-style:italic;color:var(--ink-soft);margin:0 0 1.5em}
h2.table{color:var(--rubric);border-top:1px solid var(--line);padding-top:1em}
blockquote.scripture{margin:1.4em 0;padding:.8em 1.2em;background:#fff;border-left:3px solid var(--gold);border-radius:3px}
blockquote.scripture p{margin:0 0 .3em}
blockquote.scripture cite{font:14px system-ui,sans-serif;color:var(--ink-soft);font-style:normal}
p.sep{text-align:center;color:var(--ink-soft);letter-spacing:.4em}
a.nref{color:inherit;text-decoration:none;border-bottom:2px solid rgba(169,129,47,.45);cursor:pointer}
a.nref:hover,a.nref.on{background:rgba(169,129,47,.15)}
a.ref{text-decoration:none;border-bottom:1px dotted var(--river)}
#note{position:fixed;z-index:20;right:16px;bottom:16px;max-width:420px;max-height:60vh;overflow:auto;background:#fff;border:1px solid var(--line);border-radius:8px;box-shadow:0 8px 30px rgba(0,0,0,.18);padding:14px 16px 12px;font-size:16px;line-height:1.5;display:none}
#note .h{font:600 12px system-ui,sans-serif;letter-spacing:.06em;text-transform:uppercase;color:var(--gold);margin-bottom:4px;padding-right:24px}
#note button{position:absolute;top:6px;right:8px;border:0;background:none;font-size:22px;cursor:pointer;color:var(--ink-soft)}
@media(max-width:700px){#note{left:8px;right:8px;max-width:none}}
.box{background:#fff;border:1px solid var(--line);border-radius:8px;padding:6px 18px 12px;margin:2em 0}
.box h2{margin-top:.7em;font-size:1.1rem}
.box ul,.box ol{padding-left:1.2em}
.box li{margin:.4em 0}
.watch li a{font-weight:600}
.notes-list{font-size:16px}
.notes-list dt{font-weight:600;margin-top:1em}
.notes-list dd{margin:0}
.pn{display:flex;justify-content:space-between;gap:12px;margin:2.5em 0 0;font:15px system-ui,sans-serif}
.fb{font:14px system-ui,sans-serif;color:var(--ink-soft);margin-top:2em}
.toc li{margin:.25em 0}
.fbform summary{cursor:pointer;padding:8px 0}
.fbform textarea,.fbform input{width:100%;font:inherit;font-size:16px;padding:8px;border:1px solid var(--line);border-radius:6px}
.fbform button,.cbtn{font:600 14px system-ui,sans-serif;padding:7px 16px;border:0;border-radius:6px;background:var(--river);color:#fff;cursor:pointer}
.fbmsg{font:14px system-ui,sans-serif;color:var(--river-deep)}
.toc .act{list-style:none;margin:1.2em 0 .3em -1.2em;font:600 13px system-ui,sans-serif;letter-spacing:.06em;text-transform:uppercase;color:var(--gold)}
.doors{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:14px;margin:1.5em 0}
.door{display:block;background:#fff;border:1px solid var(--line);border-radius:10px;padding:16px;text-decoration:none;color:var(--ink)}
.door:hover{border-color:var(--river);box-shadow:0 3px 12px rgba(31,75,77,.15)}
.door strong{display:block;font:600 1.15rem Fraunces,Georgia,serif;color:var(--river-deep);margin-bottom:6px}
.door span{font-size:16px;color:var(--ink-soft)}
.emmaus{font:italic 1.25rem/1.5 Spectral,Georgia,serif;border-left:3px solid var(--gold);padding-left:16px;margin:1.2em 0}
.draft{border:1px dashed var(--gold);background:#fffaf0;padding:10px 14px;border-radius:6px}
.draft::before{content:"Draft wording for John to rewrite";display:block;font:600 11px system-ui,sans-serif;letter-spacing:.06em;text-transform:uppercase;color:var(--gold);margin-bottom:4px}
.path li{margin:.8em 0}
.path .why{display:block;font-size:16px;color:var(--ink-soft)}
footer{max-width:720px;margin:0 auto;padding:20px;font:13px/1.5 system-ui,sans-serif;color:var(--ink-soft);border-top:1px solid var(--line)}
"""
NOTE_JS = """<div id="note" role="dialog" aria-live="polite"><button aria-label="Close">&times;</button><div class="h"></div><div class="b"></div></div>
<script>
(function(){var N=window.NOTES||{},box=document.getElementById('note'),cur=null;
function close(){box.style.display='none';if(cur)cur.classList.remove('on');cur=null;}
document.querySelectorAll('a.nref').forEach(function(a){a.addEventListener('click',function(e){
 var n=N[a.dataset.n];if(!n)return;e.preventDefault();
 if(cur===a){close();return;} if(cur)cur.classList.remove('on');cur=a;a.classList.add('on');
 box.querySelector('.h').textContent='Note: '+n[0];box.querySelector('.b').innerHTML=n[1];box.style.display='block';box.scrollTop=0;});});
box.querySelector('button').addEventListener('click',close);
document.addEventListener('keydown',function(e){if(e.key==='Escape')close();});
box.querySelectorAll&&box.addEventListener('click',function(e){var t=e.target.closest('a');if(t&&t.href&&t.host!==location.host){t.target='_blank';t.rel='noopener';}});
})();
</script>"""


FB_JS = r"""<script>
document.querySelectorAll('.fbform form').forEach(function(f){f.addEventListener('submit',function(e){e.preventDefault();
 var b=f.querySelector('button'),m=f.querySelector('.fbmsg');b.disabled=true;m.textContent='Sending…';
 fetch('/api/suggest',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({page:f.dataset.page,text:f.elements.rtext.value,name:f.elements.rname.value,contact:f.elements.rcontact.value})})
 .then(function(r){return r.json();}).then(function(j){if(j.ok){f.reset();m.textContent='Thank you. Your suggestion has been sent to the author.';}else{m.textContent=j.error||'Sorry, it could not be sent.';}})
 .catch(function(){m.textContent='Sorry, it could not be sent. Please try again.';}).then(function(){b.disabled=false;});});});
</script>"""


def shell(title, body, depth, extra=""):
    r = "../" * depth
    return """<!DOCTYPE html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow"><link rel="apple-touch-icon" href="/apple-touch-icon.png"><link rel="icon" type="image/png" href="/favicon.png"><title>%s</title>%s<style>%s</style></head>
<body>
<header class="top"><a class="brand" href="%sindex.html">%s</a><a href="%sread/index.html">Read</a><a href="%spaths/friend.html">Paths</a><a href="%sask/index.html">Ask</a></header>
<div class="proto">Private prototype for evaluation. The text is a draft under copy-edit and will change.</div>
<main>
%s
</main>
<footer>%s &middot; %s. Prototype built from the manuscript of 1 October 2026. Scripture quotations in the text are from the NRSV (Anglicized); Qur’an quotations are as given in the book. Scripture references link to Bible Gateway and quran.com.</footer>
%s
</body></html>""" % (html.escape(title), FONTS, CSS, r, TITLE, r, r, r, body, TITLE, AUTHOR, extra)


def write(path, text):
    p = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8").write(text)


def external_new_tab(h):
    return re.sub(r'<a href="(https?://[^"]+)"(?![^>]*target=)', r'<a href="\1" target="_blank" rel="noopener"', h)


# ------------------------------------------------------------- reading pages
if os.path.exists(OUT):
    shutil.rmtree(OUT)
pages = []
plain = []
for k, t in enumerate(READ):
    ch, name, act = nice(t)
    md = raw[t]
    sub = ""
    m = re.match(r"\s*\*([^*\n]+)\*\s*\n", md)
    if m:
        sub, md = m.group(1), md[m.end():]
    h, used, watch = body_html(t, md)
    pages.append(dict(t=t, slug=slug(t), ch=ch, name=name, act=act, sub=sub))
    notes_js = {n: notes[n] for n in used}
    head = ""
    if act:
        head += '<div class="kicker">%s</div>' % act
    head += "<h1>%s%s</h1>" % ((ch + ": ") if ch else "", html.escape(name))
    if sub:
        head += '<p class="subtitle">%s</p>' % html.escape(sub)
    extra_boxes = ""
    if watch:
        extra_boxes += '<div class="box watch" id="watch"><h2>Watch</h2><ul>' + "".join(
            '<li><a href="%s">%s</a>%s</li>' % (u, html.escape(n), (" " + html.escape(d.lstrip(": "))) if d else "") for n, u, d in watch) + "</ul></div>"
    tq = talk_for(t)
    if tq:
        extra_boxes += '<div class="box" id="talk"><h2>Talk about it</h2><ol>' + "".join("<li>%s</li>" % md_inline(q) for q in tq) + "</ol></div>"
    if used:
        extra_boxes += '<details class="box notes-list"><summary><strong>Notes for this section</strong> (%d)</summary><dl>' % len(used) + "".join(
            '<dt id="n-%s">%s</dt><dd>%s</dd>' % (n, html.escape(notes[n][0]), notes[n][1]) for n in used) + "</dl></details>"
    prev = '<a href="%s.html">&larr; %s</a>' % (slug(READ[k - 1]), html.escape(nice(READ[k - 1])[1])) if k else "<span></span>"
    nxt = '<a href="%s.html">%s &rarr;</a>' % (slug(READ[k + 1]), html.escape(nice(READ[k + 1])[1])) if k + 1 < len(READ) else "<span></span>"
    subject = "Correction: " + ((ch + " ") if ch else "") + name
    fb = ('<details class="box fbform"><summary><strong>Suggest a correction</strong> '
          '<span style="font-weight:400;color:var(--ink-soft)">: a mistake, or a reading that seems unfair to either tradition</span></summary>'
          '<form data-page="%s"><p><label>What should change, and why?<br><textarea name="rtext" required maxlength="4000" rows="5"></textarea></label></p>'
          '<p><label>Your name (optional)<br><input name="rname" maxlength="200"></label></p>'
          '<p><label>Email, if you would like a reply (optional)<br><input name="rcontact" type="email" maxlength="200"></label></p>'
          '<p><button type="submit">Send to the author</button> <span class="fbmsg" role="status"></span></p></form></details>') % html.escape(subject[12:])
    body = head + external_new_tab(h) + external_new_tab(extra_boxes) + fb + '<div class="pn">%s%s</div>' % (prev, nxt)
    script = "<script>window.NOTES=%s;</script>" % json.dumps(notes_js, ensure_ascii=False) + NOTE_JS + FB_JS
    write("read/%s.html" % slug(t), shell(((ch + ": ") if ch else "") + name + " · " + TITLE, body, 1, script))
    txt = subprocess.run(["pandoc", "-f", "html", "-t", "plain", "--wrap=none"], input=h, capture_output=True, text=True).stdout
    plain.append('<section title="%s%s">\n%s\n%s\n</section>' % ((ch + ": ") if ch else "", name,
                 txt.strip(), ("Talk about it:\n" + "\n".join("- " + clean(q) for q in tq)) if tq else ""))

# contents page
toc = ['<h1>Contents</h1><ol class="toc">']
for p in pages:
    if p["act"]:
        toc.append('<li class="act">%s</li>' % p["act"])
    toc.append('<li><a href="%s.html">%s%s</a>%s</li>' % (p["slug"], (p["ch"] + ": ") if p["ch"] else "", html.escape(p["name"]),
               (' <span style="color:var(--ink-soft);font-style:italic">· %s</span>' % html.escape(p["sub"])) if p["sub"] else ""))
toc.append("</ol>")
write("read/index.html", shell("Contents · " + TITLE, "".join(toc), 1))

# notes text for Ask
note_txt = []
for ph, hh in dict.fromkeys(notes.values()):
    note_txt.append("Note on “%s”: %s" % (ph, subprocess.run(["pandoc", "-f", "html", "-t", "plain", "--wrap=none"], input=hh, capture_output=True, text=True).stdout.strip()))
os.makedirs(SRC, exist_ok=True)
open(os.path.join(SRC, "book_text.txt"), "w", encoding="utf-8").write(
    "\n\n".join(plain) + "\n\n<notes>\n" + "\n\n".join(note_txt) + "\n</notes>")

json.dump(pages, open(os.path.join(HERE, "pages.json"), "w"), ensure_ascii=False, indent=1)
print("pages:", len(pages), "notes:", len(notes), "talk sets:", len(talk))
print("book text chars:", os.path.getsize(os.path.join(SRC, "book_text.txt")))


# ------------------------------------------------------------- home, paths, ask
P = {p["slug"]: p for p in pages}
def lnk(sl, frag="", label=None):
    p = P[sl]
    lab = label or (((p["ch"] + ": ") if p["ch"] else "") + p["name"])
    return '<a href="../read/%s.html%s">%s</a>' % (sl, frag, html.escape(lab))

chapters = [p for p in pages if p["ch"]]
DOORS = """<div class="doors">
<a class="door" href="%spaths/friend.html"><strong>I have a Muslim friend</strong><span>and I want to understand what I believe about the cross well enough to talk about it.</span></a>
<a class="door" href="%spaths/muslim.html"><strong>I am a Muslim</strong><span>and I am curious how a Christian answers the question, and how a Muslim friend replies.</span></a>
<a class="door" href="%spaths/group.html"><strong>I lead a group</strong><span>and I want sessions to work through together: a chapter, a video and questions.</span></a>
</div>"""

home = ("<p class=\"kicker\">%s</p><h1>%s</h1><p class=\"subtitle\">%s</p>" % (AUTHOR, TITLE, SUB)
        + '<p class="emmaus">“Then beginning with Moses and all the prophets, he interpreted to them the things about himself in all the scriptures.”<br><span style="font:14px system-ui,sans-serif;color:var(--ink-soft);font-style:normal">Luke 24:27 (NRSV)</span></p>'
        + '<div class="draft"><p>This book began with a question from my grandson Joshua: why did Jesus have to die to forgive our sins? '
          'Like the two friends on the road to Emmaus, we went looking for the answer by walking through the scriptures, from creation to the new creation.</p>'
          '<p>It is a Christian’s book, written in friendship with Muslims. Hamza, the Muslim friend at the table, is a composite drawn from twenty years of real friendships. '
          'Where he speaks, he speaks for himself, and the book does not ask him to agree.</p></div>'
        + "<h2>Choose a way in</h2><p>All three paths follow the same road. They begin in different places.</p>" + DOORS % ("", "", "")
        + '<p>Or <a href="read/index.html">read from the beginning</a>, or <a href="ask/index.html">ask a question about the book</a>.</p>'
        + '<p class="fb">The Ask page is answered by AI (Anthropic’s Claude) from the book’s text. The book’s acknowledgements describe how Claude assisted in its writing.</p>')
write("index.html", shell(TITLE, home, 0))

def path_page(fn, title, welcome, items):
    body = '<p class="kicker">A path through the book</p><h1>%s</h1><div class="draft">%s</div><ol class="path">' % (title, welcome)
    for item, why in items:
        body += "<li>%s%s</li>" % (item, ('<span class="why">%s</span>' % why) if why else "")
    body += "</ol>" + "<h2>Other ways in</h2>" + DOORS % ("../", "../", "../")
    write("paths/%s.html" % fn, shell(title + " · " + TITLE, body, 1))

path_page("friend", "I have a Muslim friend",
    "<p>Perhaps a friend has told you that in Islam God simply forgives, and asked why Christians need a cross. That is where this book began. "
    "This path starts with that conversation, then follows the whole story, so that you can give an answer that is your own.</p>",
    [(lnk("where-the-question-came-from"), "Joshua’s question, and the challenge from his friend."),
     (lnk("the-question-gathers-a-community"), "The friends at the park take the question up."),
     (lnk("invitation"), "How the book reads the Bible as one story, like a river."),
     ('<a href="../read/chapter-01.html">The road: Chapters 1 to 32</a>', "Read in order. Each chapter ends with At the Table, where Hamza answers in his own words."),
     (lnk("chapter-28"), "The chapter the question has been travelling towards."),
     (lnk("where-the-question-led"), "Where the conversation ended, and what it did not settle.")])

muslim_items = [(lnk("invitation"), "Read this first. It says plainly what the book is and where it is going."),
                (lnk("where-the-question-came-from"), "How a Christian grandfather and his Muslim friend came to read together.")]
for c in chapters:
    muslim_items.append((lnk(c["slug"], "#at-the-table", c["ch"] + ": " + c["name"] + ", At the Table"), None))
muslim_items += [(lnk("reading-a-friends-book"), "The Christian author turns the same critical reading on the Qur’an, and says why."),
                 (lnk("where-the-question-led"), None)]
path_page("muslim", "I am a Muslim",
    "<p>You are welcome here. This is a Christian’s book, and it argues for a Christian answer. But at every stage a Muslim friend reads alongside, "
    "and his objections are given room. This path takes you straight to those conversations, so you can hear both voices, and judge for yourself.</p>",
    muslim_items)

group_items = [(lnk("for-groups"), "How the book grows out of Scriptural Reasoning, and how to run a session.")]
for c in chapters:
    sl = c["slug"]
    group_items.append(('Session %s: %s &middot; <a href="../read/%s.html#watch">Watch</a> &middot; <a href="../read/%s.html#talk">Talk about it</a>'
                        % (c["ch"].split()[1], lnk(sl, "", c["name"]), sl, sl), html.escape(c["sub"]) if c["sub"] else None))
path_page("group", "I lead a group",
    "<p>Each chapter makes one session: read it beforehand, watch one of the suggested videos together, then use the questions. "
    "Groups of Christians and Muslims together may find the At the Table sections the best place to start talking.</p>",
    group_items)
print("home and paths built")

# ------------------------------------------------------------- ask page
ASK_CSS = """<style>
.ask-q{margin:22px 0 6px;font-weight:600}
.ask-a{margin:0 0 10px;padding:12px 16px;background:#fff;border-left:3px solid var(--river);border-radius:4px}
.ask-a p{margin:0 0 10px}.ask-a p:last-child{margin:0}
.ask-wait{color:#777;font-style:italic}.ask-err{color:var(--rubric)}
#ask-form textarea{width:100%;min-height:90px;font:inherit;padding:10px;border:1px solid var(--line);border-radius:6px}
#ask-form .row{display:flex;gap:12px;align-items:center;margin-top:8px}
#ask-form button{font:600 15px system-ui,sans-serif;padding:8px 18px;border:0;border-radius:6px;background:var(--river);color:#fff;cursor:pointer}
#ask-form button:disabled{opacity:.5}
#ask-left{color:var(--ink-soft);font:14px system-ui,sans-serif}
.ask-eg{list-style:none;padding:0}.ask-eg li{margin:6px 0}
.ask-eg button{all:unset;cursor:pointer;color:var(--river);border-bottom:1px dotted var(--river)}
</style>"""
ASK_JS = r"""<script>
(function(){
 var log=document.getElementById('ask-log'),form=document.getElementById('ask-form'),box=document.getElementById('ask-text'),btn=document.getElementById('ask-btn'),left=document.getElementById('ask-left'),hist=[];
 function esc(t){return t.replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
 function paras(t){return t.trim().split(/\n\s*\n/).map(function(p){return '<p>'+esc(p).replace(/\n/g,'<br>')+'</p>';}).join('');}
 function add(c,h){var d=document.createElement('div');d.className=c;d.innerHTML=h;log.appendChild(d);return d;}
 document.querySelectorAll('.ask-eg button').forEach(function(b){b.addEventListener('click',function(){box.value=b.textContent;form.requestSubmit();});});
 form.addEventListener('submit',function(e){e.preventDefault();var q=box.value.trim();if(!q)return;
  add('ask-q',esc(q));var a=add('ask-a ask-wait','Reading the book and writing an answer…');btn.disabled=true;box.value='';hist.push({role:'user',content:q});
  fetch('/api/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({messages:hist.slice(-10)})})
  .then(function(r){return r.json().then(function(j){return {ok:r.ok,j:j};});})
  .then(function(x){a.classList.remove('ask-wait');if(x.ok&&x.j.answer){a.innerHTML=paras(x.j.answer);hist.push({role:'assistant',content:x.j.answer});}
   else{a.classList.add('ask-err');a.textContent=(x.j&&x.j.error)||'Sorry, something went wrong.';hist.pop();}
   if(x.j&&typeof x.j.remaining==='number')left.textContent=x.j.remaining+' questions left today';else if(x.j&&x.j.answer&&x.j.remaining===null)left.textContent='No daily limit for the author';})
  .catch(function(){a.classList.remove('ask-wait');a.classList.add('ask-err');a.textContent='The question could not be sent. Please try again.';hist.pop();})
  .then(function(){btn.disabled=false;});});
 box.addEventListener('keydown',function(e){if(e.key==='Enter'&&(e.metaKey||e.ctrlKey))form.requestSubmit();});
})();
</script>"""
eg = ["Why does the book say Jesus had to die?",
      "How does Hamza answer the claim that forgiveness needs a sacrifice?",
      "What does the book mean by reading the Bible as a river?",
      "Where do the Bible and the Qur’an agree about Abraham?"]
ask = ('<h1>Ask</h1><p class="subtitle">Questions about the book, answered from its text</p>'
       '<p>Ask about anything in the book: its argument, a chapter, or what Hamza says at the table. The answer is written by AI (Anthropic’s Claude) '
       'from the book alone, in a neutral voice, and says which chapter it draws on.</p>'
       '<p class="fb">AI answers can paraphrase loosely or miss a qualification, so check anything that matters against the chapter itself. '
       'Each reader may ask 20 questions a day. Questions are sent to Anthropic to be answered and are not kept by this site.</p>'
       '<div id="ask-log" aria-live="polite"></div>'
       '<form id="ask-form"><textarea id="ask-text" maxlength="1500" aria-label="Your question" placeholder="Type your question here"></textarea>'
       '<div class="row"><button id="ask-btn" type="submit">Ask</button><span id="ask-left"></span></div></form>'
       '<p style="margin-top:22px">Or try one of these:</p><ul class="ask-eg">' + "".join('<li><button type="button">%s</button></li>' % e for e in eg) + "</ul>")
write("ask/index.html", shell("Ask · " + TITLE, ask, 1, ASK_CSS + ASK_JS))
open(os.path.join(OUT, "_headers"), "w").write("/*\n  X-Robots-Tag: noindex, nofollow\n")
open(os.path.join(OUT, "robots.txt"), "w").write("User-agent: *\nDisallow: /\n")
print("ask built")
CJS = r"""<script>
(function(){var L=document.getElementById('clist');
function esc(t){return String(t||'').replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
function load(){fetch('/api/corrections').then(function(r){return r.json();}).then(function(j){
 if(j.error){L.textContent=j.error;return;} if(!j.items.length){L.textContent='No corrections yet.';return;}
 L.innerHTML=j.items.map(function(c){return '<div class="box"><p class="kicker">'+esc(c.page)+' &middot; '+esc(new Date(c.when).toLocaleString('en-GB'))+'</p>'
  +'<p style="white-space:pre-wrap">'+esc(c.text)+'</p><p class="fb">From: '+esc(c.name||'(no name)')+(c.contact?' &middot; '+esc(c.contact):'')+(c.from?' &middot; signed in as '+esc(c.from):'')
  +'</p><p><button class="cbtn" data-id="'+esc(c.id)+'">Mark as dealt with (remove)</button></p></div>';}).join('');
 L.querySelectorAll('button').forEach(function(b){b.addEventListener('click',function(){if(!confirm('Remove this correction?'))return;
  fetch('/api/corrections',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:b.dataset.id})}).then(load);});});
 }).catch(function(){L.textContent='Could not load the corrections.';});}
load();})();
</script>"""
write("corrections/index.html", shell("Corrections · " + TITLE, '<h1>Corrections</h1><p class="subtitle">Suggestions sent by readers, newest first. Only you can see this page.</p><div id="clist">Loading…</div>', 1, CJS))
write("404.html", shell("Not found · " + TITLE, '<h1>Page not found</h1><p><a href="/index.html">Back to the start</a>.</p>', 0))
