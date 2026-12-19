import os
import re
import sqlite3
import subprocess
import sys
import urllib.parse
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

load_dotenv()
DB_PATH = os.getenv("DB_PATH", "leads.db")

st.set_page_config(
    page_title="Toufik Agent AI | Local Lead Intelligence",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Premium Dark Styling
st.markdown("""
<style>
    .stApp {
        background: radial-gradient(circle at top right, #131b2e 0%, #0a0e17 55%, #070a11 100%);
        color: #f1f5f9;
    }
    [data-testid="stSidebar"] {
        background-color: #0d1322;
        border-right: 1px solid rgba(148, 163, 184, 0.12);
    }
    .hero-box {
        background: linear-gradient(135deg, rgba(30, 41, 59, 0.75), rgba(15, 23, 42, 0.9));
        border: 1px solid rgba(56, 189, 248, 0.25);
        border-radius: 16px;
        padding: 22px 26px;
        margin-bottom: 20px;
        box-shadow: 0 10px 30px rgba(0, 0, 0, 0.35);
    }
    .hero-badge {
        display: inline-block;
        background: rgba(56, 189, 248, 0.15);
        color: #38bdf8;
        border: 1px solid rgba(56, 189, 248, 0.35);
        padding: 4px 12px;
        border-radius: 999px;
        font-size: 12px;
        font-weight: 600;
        letter-spacing: 0.5px;
        margin-bottom: 8px;
    }
    .hero-title {
        font-size: 32px;
        font-weight: 800;
        background: linear-gradient(90deg, #ffffff, #38bdf8, #818cf8);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin: 0;
    }
    .hero-sub {
        color: #94a3b8;
        font-size: 14px;
        margin-top: 6px;
    }
    [data-testid="stMetric"] {
        background: rgba(15, 23, 42, 0.85);
        border: 1px solid rgba(148, 163, 184, 0.14);
        border-radius: 14px;
        padding: 16px 18px;
        box-shadow: 0 4px 16px rgba(0, 0, 0, 0.25);
    }
    .wa-btn {
        display: inline-block;
        background: linear-gradient(90deg, #16a34a, #22c55e);
        color: #ffffff !important;
        font-weight: 700;
        text-decoration: none;
        padding: 10px 18px;
        border-radius: 10px;
        margin-top: 8px;
        box-shadow: 0 4px 14px rgba(34, 197, 94, 0.3);
    }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="hero-box">
    <div class="hero-badge">⚡ AI LEAD DISCOVERY & OUTREACH ENGINE</div>
    <h1 class="hero-title">Toufik Agent AI</h1>
    <div class="hero-sub">Hot local business leads with missing or broken websites — category-tailored & ready to close.</div>
</div>
""", unsafe_allow_html=True)


def get_conn():
    con = sqlite3.connect(DB_PATH, timeout=30.0, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL;")
    con.execute("PRAGMA busy_timeout=30000;")
    con.execute("""
        CREATE TABLE IF NOT EXISTS leads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            phone TEXT,
            email TEXT,
            address TEXT,
            website TEXT,
            website_status TEXT,
            rating REAL,
            reviews INTEGER,
            score INTEGER,
            category TEXT,
            city TEXT,
            search_category TEXT,
            outreach_status TEXT DEFAULT 'new',
            notes TEXT DEFAULT ''
        )
    """)
    cols = {r[1] for r in con.execute("PRAGMA table_info(leads)").fetchall()}
    if "outreach_status" not in cols:
        con.execute("ALTER TABLE leads ADD COLUMN outreach_status TEXT DEFAULT 'new'")
    if "notes" not in cols:
        con.execute("ALTER TABLE leads ADD COLUMN notes TEXT DEFAULT ''")
    con.commit()
    return con


def format_wa_number(phone: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 10:
        return "91" + digits
    if len(digits) == 11 and digits.startswith("0"):
        return "91" + digits[1:]
    return digits


def detect_language_from_context(city_text: str, address_text: str) -> str:
    combined = f"{city_text or ''} {address_text or ''}".lower()

    bengali_keywords = [
        "kolkata", "siliguri", "durgapur", "asansol", "howrah", "darjeeling",
        "malda", "murshidabad", "nadia", "bardhaman", "kharagpur", "haldia",
        "west bengal", "bengal", "bhagawangola", "berhampore", "baharampur"
    ]
    if any(k in combined for k in bengali_keywords):
        return "Banglish"

    hindi_keywords = [
        "delhi", "new delhi", "ncr", "noida", "gurgaon", "gurugram",
        "mumbai", "pune", "jaipur", "lucknow", "kanpur", "indore",
        "bhopal", "patna", "chandigarh", "ahmedabad", "surat", "varanasi", "agra"
    ]
    if any(k in combined for k in hindi_keywords):
        return "Hindi"

    return "English"


def get_category_profile(row: dict, fallback_cat: str) -> dict:
    raw_cat = f"{row.get('name') or ''} {row.get('search_category') or ''} {row.get('category') or ''} {fallback_cat or ''}".lower()

    if any(k in raw_cat for k in ["clinic", "dental", "hospital", "doctor", "health", "aesthetic", "medical", "skin", "physiotherapy"]):
        return {
            "audience_bn": "রোগীরা",
            "audience_en": "patients",
            "audience_hi": "patients",
            "bullets_bn": [
                "• আপনার Treatment ও Services-এর তালিকা",
                "• Doctor's Profile",
                "• Clinic Timing ও Location",
                "• সরাসরি WhatsApp Appointment Button",
            ],
            "bullets_en": [
                "• List of your Treatments & Services",
                "• Doctor's Profile",
                "• Clinic Timing & Location",
                "• Direct WhatsApp Appointment Button",
            ],
            "bullets_hi": [
                "• Aapke Treatments aur Services ki list",
                "• Doctor's Profile",
                "• Clinic Timing aur Location",
                "• Seedha WhatsApp Appointment Button",
            ],
        }

    if any(k in raw_cat for k in ["gym", "fitness", "yoga", "workout", "trainer"]):
        return {
            "audience_bn": "সদস্য ও আগ্রহীরা",
            "audience_en": "visitors",
            "audience_hi": "visitors",
            "bullets_bn": [
                "• আপনার Workout Plans ও Membership তথ্য",
                "• Trainers ও Facilities-এর বিবরণ",
                "• Timing ও Location",
                "• সরাসরি WhatsApp Inquiry Button",
            ],
            "bullets_en": [
                "• Your Workout Plans & Membership details",
                "• Trainers & Facilities overview",
                "• Timing & Location",
                "• Direct WhatsApp Inquiry Button",
            ],
            "bullets_hi": [
                "• Aapke Workout Plans aur Membership ki jaankari",
                "• Trainers aur Facilities ki detail",
                "• Timing aur Location",
                "• Seedha WhatsApp Inquiry Button",
            ],
        }

    if any(k in raw_cat for k in ["cafe", "restaurant", "food", "coffee", "bakery", "hotel", "dining"]):
        return {
            "audience_bn": "কাস্টমাররা",
            "audience_en": "customers",
            "audience_hi": "customers",
            "bullets_bn": [
                "• আপনার Menu ও Specials-এর তালিকা",
                "• Place-এর ছবি ও ambience",
                "• Timing ও Location",
                "• সরাসরি WhatsApp Order / Table Inquiry Button",
            ],
            "bullets_en": [
                "• Your Menu & Specials",
                "• Photos & ambience overview",
                "• Timing & Location",
                "• Direct WhatsApp Inquiry Button",
            ],
            "bullets_hi": [
                "• Aapka Menu aur Specials",
                "• Photos aur ambience ki detail",
                "• Timing aur Location",
                "• Seedha WhatsApp Inquiry Button",
            ],
        }

    return {
        "audience_bn": "কাস্টমাররা",
        "audience_en": "customers",
        "audience_hi": "customers",
        "bullets_bn": [
            "• আপনার Services ও Offerings-এর তালিকা",
            "• কাজের ধরণ ও মূল তথ্যের বিবরণ",
            "• Timing ও Location",
            "• সরাসরি WhatsApp Inquiry Button",
        ],
        "bullets_en": [
            "• List of your Services & Offerings",
            "• Key business details",
            "• Timing & Location",
            "• Direct WhatsApp Inquiry Button",
        ],
        "bullets_hi": [
            "• Aapki Services aur Offerings ki list",
            "• Zaroori business jaankari",
            "• Timing aur Location",
            "• Seedha WhatsApp Inquiry Button",
        ],
    }


def build_grounded_pitch_message(row: dict, sender_name: str, lang: str, fallback_cat: str) -> str:
    biz_name = (row.get("name") or "your business").strip()
    w_stat = (row.get("website_status") or "none").strip().lower()
    rating = row.get("rating")
    reviews = row.get("reviews")
    has_good_reviews = (rating is not None and float(rating) >= 4.0) or (
        reviews is not None and int(reviews) >= 20
    )
    prof = get_category_profile(row, fallback_cat)

    if lang == "Hindi":
        if w_stat == "broken":
            review_line = "Aapki achhi ratings/reviews dekh kar achha laga." if has_good_reviews else "Google Maps par aapki listing dekhi."
            obs_line = "Maine dekha ki aapki website abhi sahi se open nahi ho rahi hai."
        else:
            review_line = "Aapki achhi ratings/reviews dekh kar achha laga." if has_good_reviews else "Google Maps par aapki listing dekhi."
            obs_line = "Maine dekha ki abhi koi website linked nahi hai."

        bullets_text = "\n".join(prof["bullets_hi"])
        return (
            f"Namaste {biz_name},\n"
            f"Main {sender_name} hoon. Google Maps par aapki profile dekhi. {review_line}\n\n"
            f"{obs_line}\n\n"
            f"Isliye maine ek Professional 1-Page Website ka Demo banane ka plan kiya hai, jisme hoga:\n"
            f"{bullets_text}\n\n"
            f"Isse Google se aane wale naye {prof['audience_hi']} aasani se jaankari le sakenge aur sampark kar sakenge.\n\n"
            f"Hamari Website Development Service ₹3,000 se shuru hai (Domain aur Hosting alag).\n\n"
            f"Kya aap mera banaya hua Demo Website dekhna chahenge?\n\n"
            f"Dhanyavaad,\n"
            f"{sender_name}"
        )

    if lang == "English":
        if w_stat == "broken":
            review_line = "Good to see your positive reviews on Google Maps." if has_good_reviews else "I came across your Google Maps profile."
            obs_line = "I noticed your website is currently not loading properly."
        else:
            review_line = "Good to see your positive reviews on Google Maps." if has_good_reviews else "I came across your Google Maps profile."
            obs_line = "I noticed there is no website linked yet."

        bullets_text = "\n".join(prof["bullets_en"])
        return (
            f"Hello {biz_name},\n"
            f"I'm {sender_name}. I checked your profile on Google Maps. {review_line}\n\n"
            f"{obs_line}\n\n"
            f"So I planned a Professional 1-Page Website Demo featuring:\n"
            f"{bullets_text}\n\n"
            f"This helps new {prof['audience_en']} from Google easily find details and reach out.\n\n"
            f"Our Website Development Service starts from ₹3,000 (Domain & Hosting separate).\n\n"
            f"Would you be interested in seeing the Demo Website I create?\n\n"
            f"Thank you,\n"
            f"{sender_name}"
        )

    # Default: Banglish
    if w_stat == "broken":
        review_line = "Google Maps-e bhalo review dekhe bhalo laglo." if has_good_reviews else "Google Maps-e apnader profile-ti dekhlam."
        obs_line = "Ami lokkho korlam, apnader website-ti thikmoto open hocche na."
    else:
        review_line = "Google Maps-e bhalo review dekhe bhalo laglo." if has_good_reviews else "Google Maps-e apnader profile-ti dekhlam."
        obs_line = "Ami lokkho korlam, apnader nijoswo website khuje pelam na."

    bullets_text = "\n".join(prof["bullets_bn"])
    return (
        f"Nomoskar {biz_name},\n"
        f"Ami {sender_name}. Google Maps-e apnader profile-ti dekhlam. {review_line}\n\n"
        f"{obs_line}\n\n"
        f"Tai ekta Professional 1-Page Website-er Demo toiri korar porikolpona korechi, jekhane thakbe:\n"
        f"{bullets_text}\n\n"
        f"Er fole Google theke asha notun {prof['audience_bn']} shohojei jante parben ebong jogajog korte parben.\n\n"
        f"Amar Website Development Service-er dam ₹3,000 theke shuru (Domain o Hosting alada).\n\n"
        f"Apni ki amar toiri kora Demo Website-ti dekhte agrohi?\n\n"
        f"Dhonnobad,\n"
        f"{sender_name}"
    )


con = get_conn()

# Sidebar
with st.sidebar:
    st.markdown("### ⚡ Toufik Agent AI")
    st.caption("Google Maps Hot Lead Scanner")
    st.divider()
    with st.form("search_form"):
        city = st.text_input("City (শহর)", value="Siliguri")
        search_cat = st.text_input("Category (ক্যাটাগরি)", value="clinic")
        limit = st.number_input("Lead Limit", min_value=1, max_value=50, value=15)
        submitted = st.form_submit_button("🚀 Scan & Score Leads", use_container_width=True)

    if submitted:
        if not city.strip() or not search_cat.strip():
            st.warning("City ebong Category duitoi din.")
        else:
            with st.spinner("Scanning Google Maps & verifying websites..."):
                cmd = [
                    sys.executable,
                    "leadhunter.py",
                    "--city",
                    city.strip(),
                    "--category",
                    search_cat.strip(),
                    "--limit",
                    str(int(limit)),
                ]
                res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if res.returncode == 0:
                st.success("Scan Complete!")
                if res.stdout.strip():
                    st.code(res.stdout.strip())
                st.button("🔄 Refresh Leads View", on_click=st.rerun)
            else:
                st.error("Scan failed:")
                st.code((res.stderr or res.stdout or "Unknown error").strip())

# Metrics
all_rows = con.execute("SELECT * FROM leads ORDER BY score DESC, reviews DESC, id DESC").fetchall()
df_all = pd.DataFrame([dict(r) for r in all_rows]) if all_rows else pd.DataFrame()

if not df_all.empty:
    is_no_good_site = df_all["website_status"].fillna("none").isin(["none", "broken"])
    df_hot_only = df_all[(df_all["category"] == "Hot") & is_no_good_site].copy()
else:
    df_hot_only = pd.DataFrame()

total_cnt = len(df_all)
hot_cnt = len(df_hot_only)
phone_hot_cnt = (
    int((df_hot_only["phone"].fillna("").str.strip() != "").sum())
    if hot_cnt
    else 0
)
contacted_cnt = (
    int((df_hot_only["outreach_status"].fillna("new") != "new").sum())
    if hot_cnt
    else 0
)

m1, m2, m3, m4 = st.columns(4)
m1.metric("Total Scanned", total_cnt)
m2.metric("🔥 Hot Leads (No/Broken Site)", hot_cnt)
m3.metric("📞 Hot + Phone", phone_hot_cnt)
m4.metric("✅ Contacted", contacted_cnt)

st.markdown("<br>", unsafe_allow_html=True)

if df_hot_only.empty:
    st.info("Ekhono kono Hot lead nei (jader website nei ba broken). Left sidebar theke scan korun.")
    st.stop()

# Filters (Hot only)
f1, f2, f3, f4 = st.columns([1.1, 1.1, 1.3, 2])
cat_filter = f1.selectbox("Lead Tier", ["Hot"], index=0)
status_filter = f2.selectbox("Outreach Status", ["All", "new", "contacted", "replied", "closed"])
only_phone = f3.checkbox("Only with Phone Number", value=True)
search_txt = f4.text_input("Search Lead", placeholder="Name, area, or city...")

filtered = df_hot_only.copy()
if status_filter != "All":
    filtered = filtered[filtered["outreach_status"].fillna("new") == status_filter]
if only_phone:
    filtered = filtered[filtered["phone"].fillna("").str.strip() != ""]
if search_txt.strip():
    q = search_txt.strip().lower()
    mask = (
        filtered["name"].fillna("").str.lower().str.contains(q)
        | filtered["address"].fillna("").str.lower().str.contains(q)
        | filtered["city"].fillna("").str.lower().str.contains(q)
    )
    filtered = filtered[mask]

st.subheader(f"🔥 Hot Lead Pipeline ({len(filtered)} leads)")

display_cols = [
    c for c in ["id", "score", "category", "name", "phone", "website_status", "reviews", "outreach_status", "address", "notes"]
    if c in filtered.columns
]
st.dataframe(filtered[display_cols], use_container_width=True, hide_index=True)

csv_bytes = filtered[display_cols].to_csv(index=False).encode("utf-8-sig")
st.download_button(
    label="⬇️ Export Hot Leads (CSV)",
    data=csv_bytes,
    file_name="toufik_agent_ai_hot.csv",
    mime="text/csv",
)

st.divider()

# Outreach & CRM Panel
st.subheader("🎯 Quick Outreach & CRM Update")

hide_done_pitch = st.checkbox(
    "Hide contacted/replied/closed from Pitch list",
    value=True,
    key="hide_done_pitch",
)

pitch_pool = filtered.copy()
if hide_done_pitch:
    pitch_pool = pitch_pool[pitch_pool["outreach_status"].fillna("new") == "new"]

options_map = {
    f"#{r['id']} | [{r['score']}pt {r['category']}] {r['name']} ({r['phone'] or 'No Phone'})": r["id"]
    for _, r in pitch_pool.iterrows()
}

if options_map:
    labels = list(options_map.keys())
    ids = list(options_map.values())

    saved_lead_id = st.session_state.get("selected_lead_id")
    default_index = ids.index(saved_lead_id) if saved_lead_id in ids else 0

    selected_label = st.selectbox(
        "Select a Business to Pitch",
        labels,
        index=default_index,
        key="business_picker",
    )
    lead_id = options_map[selected_label]
    st.session_state["selected_lead_id"] = lead_id

    cur_row = dict(con.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone())

    c_left, c_right = st.columns(2)
    with c_left:
        statuses = ["new", "contacted", "replied", "closed"]
        cur_status = cur_row.get("outreach_status") or "new"
        new_status = st.selectbox(
            "Pipeline Status",
            statuses,
            index=statuses.index(cur_status) if cur_status in statuses else 0,
            key=f"status_{lead_id}",
        )
        new_notes = st.text_area(
            "Client Notes",
            value=cur_row.get("notes") or "",
            height=110,
            key=f"notes_{lead_id}",
        )
        if st.button("💾 Save Progress", use_container_width=True):
            con.execute(
                "UPDATE leads SET outreach_status = ?, notes = ? WHERE id = ?",
                (new_status, new_notes, lead_id),
            )
            con.commit()
            if new_status != "new" and st.session_state.get("hide_done_pitch", True):
                st.session_state.pop("selected_lead_id", None)
                st.session_state.pop("business_picker", None)
            else:
                st.session_state["selected_lead_id"] = lead_id
            st.success("Status & notes saved!")
            st.rerun()

    with c_right:
        sender = os.getenv("SENDER_NAME", "Toufik")
        auto_lang = detect_language_from_context(
            cur_row.get("city") or city,
            cur_row.get("address") or "",
        )
        selected_lang_mode = st.selectbox(
            "Message Language",
            ["Auto", "Banglish", "Hindi", "English"],
            index=0,
            key=f"lang_mode_{lead_id}",
        )
        effective_lang = auto_lang if selected_lang_mode == "Auto" else selected_lang_mode
        st.caption(f"Active Language: **{effective_lang}**")

        sample_msg = build_grounded_pitch_message(cur_row, sender, effective_lang, search_cat)
        edited_msg = st.text_area(
            "WhatsApp / Pitch Message",
            value=sample_msg,
            height=240,
            key=f"msg_box_{lead_id}_{effective_lang}",
        )

        wa_num = format_wa_number(cur_row.get("phone") or "")
        if wa_num:
            wa_url = f"https://wa.me/{wa_num}?text={urllib.parse.quote(edited_msg)}"
            st.markdown(f'<a href="{wa_url}" target="_blank" class="wa-btn">💬 Send on WhatsApp</a>', unsafe_allow_html=True)
        else:
            st.caption("Ei lead-er phone number nei.")
