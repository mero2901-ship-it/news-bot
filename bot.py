import json, os, re, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from email.utils import parsedate_to_datetime

TOKEN = os.environ.get("BOT_TOKEN", "") .strip()
CHANNEL = "@FASTERFANTASY"

# كلمات البحث في أخبار جوجل
SEARCHES = ["فانتازي الدوري الإنجليزي", "الدوري الإنجليزي"]

# مصادر إضافية (مثلا حساب X بعد تحويله RSS): ("اسم المصدر", "لينك RSS")
EXTRA_FEEDS = []

# المصادر الموثوقة بس (عدل براحتك)
TRUSTED = ["365Scores", "FilGoal", "في الجول", "يلاكورة", "يلا كورة", "Yallakora",
           "كووورة", "beIN", "سكاي نيوز", "العربية", "اليوم السابع"]

MAX_PER_RUN = 3     # أقصى عدد أخبار في المرة
MAX_AGE_HOURS = 6   # تجاهل الأخبار الأقدم من كده

def google(q):
    return ("https://news.google.com/rss/search?q=" + urllib.parse.quote(q + " when:1d")
            + "&hl=ar&gl=EG&ceid=EG:ar")

def read(url, name=None):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    root = ET.fromstring(urllib.request.urlopen(req, timeout=30).read())
    now = datetime.now(timezone.utc)
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        date = it.findtext("pubDate")
        if not title or not date:
            continue
        date = parsedate_to_datetime(date)
        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        if now - date > timedelta(hours=MAX_AGE_HOURS):
            continue
        source = name
        if not source:
            source = (it.findtext("source") or "").strip()
            if not source or not any(t.lower() in source.lower() for t in TRUSTED):
                continue  # خبر من غير مصدر موثوق
            title = title.removesuffix(" - " + source)
        yield date, source, title

def style(source, title):
    title = re.sub(r"https?://\S+", "", title)
    title = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]", "", title)
    title = " ".join(title.split()).rstrip(" .")
    if "رومانو" in title or "Romano" in source:
        head = "🚨🚨🚨 فابريزو رومانو :"
    else:
        head = f"🚨🚨🚨 عـــاجـــل {source} :"
    return f"{head}\n\n• {title}."

def send(text):
    data = urllib.parse.urlencode({"chat_id": CHANNEL, "text": text}).encode()
    urllib.request.urlopen(f"https://api.telegram.org/bot{TOKEN}/sendMessage", data, timeout=30)

def similar(a, b):
    return SequenceMatcher(None, a, b).ratio() > 0.7

def main():
    seen = json.load(open("seen.json", encoding="utf-8")) if os.path.exists("seen.json") else []
    items = []
    for url, name in [(google(q), None) for q in SEARCHES] + [(u, n) for n, u in EXTRA_FEEDS]:
        try:
            items += list(read(url, name))
        except Exception as e:
            print("feed error:", url, e)
    sent = 0
    for _, source, title in sorted(items, reverse=True):
        if sent >= MAX_PER_RUN:
            break
        if any(similar(title, old) for old in seen):
            continue
        send(style(source, title))
        seen.append(title)
        json.dump(seen[-500:], open("seen.json", "w", encoding="utf-8"), ensure_ascii=False)
        sent += 1
        time.sleep(3)
    print("sent", sent)

if __name__ == "__main__":
    main()
