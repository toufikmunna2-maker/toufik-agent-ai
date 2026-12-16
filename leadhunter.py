"""LeadHunter AI - core pipeline: discover, verify, score, store."""
import argparse
import os
import sqlite3
import time
from datetime import datetime
import requests
from dotenv import load_dotenv

load_dotenv()
SERPAPI_KEY = os.getenv("SERPAPI_KEY", "")
DB_PATH = os.getenv("DB_PATH", "leads.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    place_id TEXT UNIQUE,
    name TEXT,
    phone TEXT,
    email TEXT,
    website TEXT,
    address TEXT,
    rating REAL,
    reviews INTEGER,
    website_status TEXT DEFAULT 'unknown',
    score INTEGER DEFAULT 0,
    category TEXT DEFAULT 'Low',
    email_sent INTEGER DEFAULT 0,
    followup_count INTEGER DEFAULT 0,
    status TEXT DEFAULT 'new',
    demo_url TEXT,
    notes TEXT,
    created_at TEXT,
    updated_at TEXT
)"""


def init_db():
    con = sqlite3.connect(DB_PATH, timeout=30.0)
    con.execute("PRAGMA journal_mode=WAL;")
    con.execute("PRAGMA busy_timeout=30000;")
    con.execute(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(leads)").fetchall()}
    missing_cols = {
        "place_id": "TEXT",
        "email": "TEXT",
        "website": "TEXT",
        "address": "TEXT",
        "rating": "REAL",
        "reviews": "INTEGER",
        "website_status": "TEXT DEFAULT 'unknown'",
        "score": "INTEGER DEFAULT 0",
        "category": "TEXT DEFAULT 'Low'",
        "email_sent": "INTEGER DEFAULT 0",
        "followup_count": "INTEGER DEFAULT 0",
        "status": "TEXT DEFAULT 'new'",
        "demo_url": "TEXT",
        "notes": "TEXT",
        "created_at": "TEXT",
        "updated_at": "TEXT",
    }
    for col_name, col_type in missing_cols.items():
        if col_name not in cols:
            con.execute(f"ALTER TABLE leads ADD COLUMN {col_name} {col_type}")
    con.commit()
    return con


def search_maps(city, category, limit=20):
    if not SERPAPI_KEY:
        raise SystemExit("SERPAPI_KEY পাওয়া যায়নি — .env ফাইলে বসান")
    params = {
        "engine": "google_maps",
        "q": f"{category} {city}",
        "api_key": SERPAPI_KEY,
        "hl": "en",
    }
    r = requests.get("https://serpapi.com/search.json", params=params, timeout=30)
    r.raise_for_status()
    data = r.json()
    if data.get("error"):
        print("SerpApi Error:", data.get("error"))
        return []
    return data.get("local_results", [])[:limit]


def check_website(url):
    if not url:
        return "none"
    url = url if url.startswith("http") else "https://" + url
    try:
        r = requests.get(
            url,
            timeout=8,
            headers={"User-Agent": "Mozilla/5.0 (LeadHunter)"},
        )
        return "ok" if r.status_code < 400 else "broken"
    except Exception:
        return "broken"


def score_lead(website_status, has_phone, has_email, rating, reviews):
    s = 0
    if website_status == "none":
        s += 40
    elif website_status == "broken":
        s += 50
    if has_phone:
        s += 10
    if has_email:
        s += 15
    if (rating or 0) >= 4.0:
        s += 10
    rv = reviews or 0
    if rv >= 50:
        s += 10
    if rv >= 200:
        s += 10
    if rv >= 500:
        s += 10
    return s


def categorize(score):
    return "Hot" if score >= 50 else ("Warm" if score >= 30 else "Low")


def upsert_lead(con, raw):
    b = {
        "place_id": raw.get("place_id") or raw.get("data_id"),
        "name": raw.get("title"),
        "phone": raw.get("phone"),
        "email": raw.get("email"),
        "website": raw.get("website"),
        "address": raw.get("address"),
        "rating": raw.get("rating"),
        "reviews": raw.get("reviews"),
    }
    if not b["place_id"] or not b["name"]:
        return None
    b["website_status"] = check_website(b["website"])
    b["score"] = score_lead(
        b["website_status"],
        bool(b["phone"]),
        bool(b["email"]),
        b["rating"],
        b["reviews"],
    )
    b["category"] = categorize(b["score"])

    # যাদের ওয়েবসাইট ভালো আছে তারা Hot হবে না
    has_website_link = bool((b.get("website") or "").strip())
    if b["website_status"] == "ok" or (has_website_link and b["website_status"] != "broken"):
        if b["category"] == "Hot":
            b["category"] = "Warm"

    now = datetime.now().isoformat(timespec="seconds")

    exists = con.execute(
        "SELECT id FROM leads WHERE place_id=?",
        (b["place_id"],),
    ).fetchone()
    if exists:
        con.execute(
            """UPDATE leads SET phone=?, email=?, website=?, website_status=?,
               rating=?, reviews=?, score=?, category=?, updated_at=?
               WHERE place_id=?""",
            (
                b["phone"],
                b["email"],
                b["website"],
                b["website_status"],
                b["rating"],
                b["reviews"],
                b["score"],
                b["category"],
                now,
                b["place_id"],
            ),
        )
        return None
    con.execute(
        """INSERT INTO leads(place_id,name,phone,email,website,address,
           rating,reviews,website_status,score,category,created_at,updated_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            b["place_id"],
            b["name"],
            b["phone"],
            b["email"],
            b["website"],
            b["address"],
            b["rating"],
            b["reviews"],
            b["website_status"],
            b["score"],
            b["category"],
            now,
            now,
        ),
    )
    return b


def run(city, category, limit, sleep=1.0):
    con = init_db()
    try:
        results = search_maps(city, category, limit)
        new, updated = [], 0
        for raw in results:
            b = upsert_lead(con, raw)
            if b:
                new.append(b)
            else:
                updated += 1
            time.sleep(sleep)
        con.commit()
        print(
            f"নতুন লিড: {len(new)} | আপডেট: {updated} | মোট Hot লিড: "
            f"{sum(1 for x in new if x['category']=='Hot')}"
        )
        for x in sorted(new, key=lambda z: -z["score"]):
            print(
                f"  [{x['category']:>4}] {x['score']:>3}pt  {x['name']}  "
                f"({x['website_status']}, {x['reviews'] or 0} reviews)"
            )
        return new
    finally:
        con.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", required=True)
    ap.add_argument("--category", default="cafe")
    ap.add_argument("--limit", type=int, default=20)
    a = ap.parse_args()
    run(a.city, a.category, a.limit)
