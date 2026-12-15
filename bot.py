import html, json, os, random, re, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from email.utils import parsedate_to_datetime

TOKEN = os.environ.get("BOT_TOKEN", "").strip()
CHANNEL = "@FASTERFANTASY"

# ---------- الإعدادات (عدّل براحتك) ----------
# حسابات X: "اليوزر": "الاسم اللي يظهر في الخبر"
X_ACCOUNTS = {
    "TrendEPL": "Trend EPL",
    "FabrizioRomano": "فابريزيو رومانو",
    "David_Ornstein": "ديفيد أورنستين",
    "OfficialFPL": "الفانتازي الرسمي",
}
# مواقع وسيطة تعمل RSS لحسابات X (ممكن تقف أو تتغير)
NITTER = ["https://teapawt.org", "https://nitter.mie.foundation", "https://nitter.netbub.com"]

# مواقع عربية (RSS) - الاسم: اللينك
SITE_FEEDS = {
    "في الجول": "https://www.filgoal.com/section/3/rss/%D8%A3%D9%88%D8%B1%D9%88%D8%A8%D8%A7",
}
SITE_KEYWORDS = ["الدوري الإنجليزي", "الإنجليزي", "ليفربول", "سيتي", "يونايتد", "أرسنال", "تشيلسي",
                 "توتنهام", "نيوكاسل", "فانتازي"]

GOOGLE_SEARCHES = ["فانتازي الدوري الإنجليزي", "الدوري الإنجليزي"]
GOOGLE_TRUSTED = ["365Scores", "FilGoal", "في الجول", "كووورة", "beIN", "سكاي نيوز",
                  "العربية", "اليوم السابع"]
MAX_GOOGLE_PER_RUN = 1   # أخبار جوجل قليلة لأنها من غير صور

MAX_PER_RUN = 3
MAX_AGE_HOURS = 6
GAP_SECONDS = (180, 240)   # فاصل 3-4 دقايق بين كل بوست

# كلمات -> بحث صورة في ويكيبيديا (لاعبين أولا ثم أندية)
IMAGE_KEYS = [
    ("صلاح", "محمد صلاح لاعب كرة قدم"), ("هالاند", "إرلينغ هالاند"), ("مرموش", "عمر مرموش"),
    ("ليفربول", "ليفربول نادي كرة قدم"), ("مانشستر سيتي", "مانشستر سيتي نادي كرة قدم"),
    ("مانشستر يونايتد", "مانشستر يونايتد نادي كرة قدم"), ("أرسنال", "أرسنال نادي كرة قدم"),
    ("تشيلسي", "تشيلسي نادي كرة قدم"), ("توتنهام", "توتنهام هوتسبير"),
    ("نيوكاسل", "نيوكاسل يونايتد"), ("أستون فيلا", "أستون فيلا"), ("برايتون", "برايتون آند هوف ألبيون"),
    ("وست هام", "وست هام يونايتد"), ("برينتفورد", "برينتفورد نادي كرة قدم"), ("فولهام", "فولهام نادي كرة قدم"),
    ("كريستال بالاس", "كريستال بالاس"), ("إيفرتون", "إيفرتون نادي كرة قدم"), ("ليدز", "ليدز يونايتد"),
    ("سندرلاند", "سندرلاند نادي كرة قدم"), ("بورنموث", "أيه إف سي بورنموث"),
    ("نوتنغهام", "نوتنغهام فورست"), ("وولفر", "وولفرهامبتون"), ("بيرنلي", "بيرنلي نادي كرة قدم"),
]
DEFAULT_IMAGE_SEARCH = "الدوري الإنجليزي الممتاز"
# -----------------------------------------------

def http(url, data=None, timeout=30):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=timeout).read()

def parse_date(s):
    d = parsedate_to_datetime(s)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)

def fresh(d):
    return datetime.now(timezone.utc) - d <= timedelta(hours=MAX_AGE_HOURS)

def clean(text):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[#@]\w+", lambda m: m.group(0)[1:] if m.group(0)[0] == "#" else "", text)
    text = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]", "", text)
    return " ".join(text.split()).strip(" .")

def is_latin(text):
    letters = [c for c in text if c.isalpha()]
    return bool(letters) and sum(c.isascii() for c in letters) / len(letters) > 0.6

def translate(text):
    try:
        url = ("https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=ar&dt=t&q="
               + urllib.parse.quote(text))
        data = json.loads(http(url))
        return "".join(seg[0] for seg in data[0] if seg[0]).strip(" .")
    except Exception as e:
        print("translate error:", e)
        return None

# ---------- جلب الأخبار ----------
def x_image(src):
    m = re.search(r"/pic/(?:orig/)?(.+?)(?:\?|$)", src)
    if not m:
        return src if src.startswith("http") else None
    return "https://pbs.twimg.com/" + urllib.parse.unquote(m.group(1))

def get_x(user, name):
    for inst in NITTER:
        try:
            root = ET.fromstring(http(f"{inst}/{user}/rss"))
            items = list(root.iter("item"))
            if not items:
                continue
            out = []
            for it in items:
                title = (it.findtext("title") or "").strip()
                date = it.findtext("pubDate")
                if not date or title.startswith(("R to ", "RT by ")):
                    continue
                d = parse_date(date)
                if not fresh(d):
                    continue
                desc = it.findtext("description") or ""
                m = re.search(r'<img[^>]+src="([^"]+)"', html.unescape(desc))
                img = x_image(m.group(1)) if m else None
                out.append(dict(date=d, source=name, text=title, img=img, kind="x"))
            return out
        except Exception as e:
            print("nitter error:", inst, user, e)
    return []

def get_site(name, url):
    out = []
    try:
        root = ET.fromstring(http(url))
    except Exception as e:
        print("site error:", name, e)
        return out
    ns = {"m": "http://search.yahoo.com/mrss/"}
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        date = it.findtext("pubDate")
        if not title or not date or not any(k in title for k in SITE_KEYWORDS):
            continue
        d = parse_date(date)
        if not fresh(d):
            continue
        img = None
        enc = it.find("enclosure")
        if enc is not None and "image" in (enc.get("type") or "image"):
            img = enc.get("url")
        mc = it.find("m:content", ns)
        if mc is not None and not img:
            img = mc.get("url")
        out.append(dict(date=d, source=name, text=title, img=img, kind="site"))
    return out

def get_google(q):
    url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(q + " when:1d")
           + "&hl=ar&gl=EG&ceid=EG:ar")
    out = []
    try:
        root = ET.fromstring(http(url))
    except Exception as e:
        print("google error:", e)
        return out
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        date = it.findtext("pubDate")
        source = (it.findtext("source") or "").strip()
        if not title or not date or not source:
            continue
        if not any(t.lower() in source.lower() for t in GOOGLE_TRUSTED):
            continue
        d = parse_date(date)
        if fresh(d):
            out.append(dict(date=d, source=source, text=title.removesuffix(" - " + source),
                            img=None, kind="google"))
    return out

# ---------- الصور ----------
def wiki_image(query):
    try:
        url = ("https://ar.wikipedia.org/w/api.php?action=query&generator=search&gsrlimit=1"
               "&prop=pageimages&piprop=thumbnail&pithumbsize=900&format=json&gsrsearch="
               + urllib.parse.quote(query))
        pages = json.loads(http(url))["query"]["pages"]
        for p in pages.values():
            if "thumbnail" in p:
                return p["thumbnail"]["source"]
    except Exception as e:
        print("wiki error:", query, e)
    return None

def pick_image(text):
    for key, query in IMAGE_KEYS:
        if key in text:
            img = wiki_image(query)
            if img:
                return img
    return wiki_image(DEFAULT_IMAGE_SEARCH)

# ---------- النشر ----------
def esc(s):
    return html.escape(s, quote=False)

def build(item, body):
    body = body.rstrip(" .")
    if item["kind"] == "x":
        head = f"🚨🚨🚨 {item['source']} :"
    else:
        head = f"🚨🚨🚨 عـــاجـــل {item['source']} :"
    msg = f"<b>{esc(head)}</b>\n\n<b>• {esc(body)}.</b>"
    if "here we go" in item["text"].lower():
        msg += "\n\n<b>HERE WE GO 👊🔥.</b>"
    return msg

def tg(method, **fields):
    fields["chat_id"] = CHANNEL
    fields["parse_mode"] = "HTML"
    http(f"https://api.telegram.org/bot{TOKEN}/{method}", urllib.parse.urlencode(fields).encode())

def upload_photo(img, msg):
    data = http(img, timeout=60)
    boundary = "----b" + str(random.randint(10**8, 10**9))
    parts = []
    for k, v in (("chat_id", CHANNEL), ("parse_mode", "HTML"), ("caption", msg)):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="p.jpg"\r\n'
                 f'Content-Type: image/jpeg\r\n\r\n'.encode() + data + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    req = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/sendPhoto", b"".join(parts),
                                 headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    urllib.request.urlopen(req, timeout=60)

def send(msg, img):
    if img:
        try:
            tg("sendPhoto", photo=img, caption=msg)
            return
        except Exception as e:
            print("photo url failed:", img, e)
        try:
            upload_photo(img, msg)
            return
        except Exception as e:
            print("photo upload failed:", img, e)
    tg("sendMessage", text=msg)

def similar(a, b):
    return SequenceMatcher(None, a, b).ratio() > 0.7

def main():
    seen = json.load(open("seen.json", encoding="utf-8")) if os.path.exists("seen.json") else []
    items = []
    for user, name in X_ACCOUNTS.items():
        items += get_x(user, name)
    for name, url in SITE_FEEDS.items():
        items += get_site(name, url)
    for q in GOOGLE_SEARCHES:
        items += get_google(q)
    print("candidates:", len(items))

    sent = google_sent = 0
    for item in sorted(items, key=lambda i: i["date"], reverse=True):
        if sent >= MAX_PER_RUN:
            break
        if item["kind"] == "google" and google_sent >= MAX_GOOGLE_PER_RUN:
            continue
        text = clean(item["text"])
        if not text or any(similar(text, old) for old in seen):
            continue
        body = translate(text) if is_latin(text) else text
        if not body:
            continue
        img = item["img"] or pick_image(body)
        if sent:
            time.sleep(random.randint(*GAP_SECONDS))
        send(build(item, body), img)
        seen.append(text)
        json.dump(seen[-500:], open("seen.json", "w", encoding="utf-8"), ensure_ascii=False)
        sent += 1
        google_sent += item["kind"] == "google"
    print("sent", sent)

if __name__ == "__main__":
    main()
