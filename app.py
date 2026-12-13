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
    <div class="hero-sub">High-converting local business leads with missing or broken websites — scored, verified & ready to close.</div>
</div>
""", unsafe_allow_html=True)


def get_conn():
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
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


con = get_conn()

# Sidebar
with st.sidebar:
    st.markdown("### ⚡ Toufik Agent AI")
    st.caption("Google Maps Lead Scanner")
    st.divider()
    with st.form("search_form"):
        city = st.text_input("City (শহর)", value="Siliguri")
        search_cat = st.text_input("Category (ক্যাটাগরি)", value="gyms")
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

total_cnt = len(df_all)
hot_cnt = int((df_all["category"] == "Hot").sum()) if total_cnt else 0
phone_hot_cnt = (
    int(((df_all["category"] == "Hot") & (df_all["phone"].fillna("").str.strip() != "")).sum())
    if total_cnt
    else 0
)
contacted_cnt = (
    int((df_all["outreach_status"].fillna("new") != "new").sum()) if total_cnt else 0
)

m1, m2, m3, m4 = st.columns(4)
m1.metric("Total Leads", total_cnt)
m2.metric("🔥 Hot Leads", hot_cnt)
m3.metric("📞 Hot + Phone", phone_hot_cnt)
m4.metric("✅ Contacted", contacted_cnt)

st.markdown("<br>", unsafe_allow_html=True)

if df_all.empty:
    st.info("Ekhono kono lead nei. Left sidebar theke City ar Category diye prothom scan korun.")
    st.stop()

# Filters
f1, f2, f3, f4 = st.columns([1.1, 1.1, 1.3, 2])
cat_filter = f1.selectbox("Lead Tier", ["All", "Hot", "Warm", "Low"], index=1 if hot_cnt else 0)
status_filter = f2.selectbox("Outreach Status", ["All", "new", "contacted", "replied", "closed"])
only_phone = f3.checkbox("Only with Phone Number", value=True)
search_txt = f4.text_input("Search Lead", placeholder="Name, area, or city...")

filtered = df_all.copy()
if cat_filter != "All":
    filtered = filtered[filtered["category"] == cat_filter]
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

st.subheader(f"📋 Lead Pipeline ({len(filtered)} leads)")

display_cols = [
    c for c in ["id", "score", "category", "name", "phone", "website_status", "reviews", "outreach_status", "address", "notes"]
    if c in filtered.columns
]
st.dataframe(filtered[display_cols], use_container_width=True, hide_index=True)

csv_bytes = filtered[display_cols].to_csv(index=False).encode("utf-8-sig")
st.download_button(
    label="⬇️ Export Filtered Leads (CSV)",
    data=csv_bytes,
    file_name=f"toufik_agent_ai_{cat_filter.lower()}.csv",
    mime="text/csv",
)

st.divider()

# Outreach & CRM Panel
st.subheader("🎯 Quick Outreach & CRM Update")
options_map = {
    f"#{r['id']} | [{r['score']}pt {r['category']}] {r['name']} ({r['phone'] or 'No Phone'})": r["id"]
    for _, r in filtered.iterrows()
}

if options_map:
    selected_label = st.selectbox("Select a Business to Pitch", list(options_map.keys()))
    lead_id = options_map[selected_label]
    cur_row = dict(con.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone())

    c_left, c_right = st.columns(2)
    with c_left:
        new_status = st.selectbox(
            "Pipeline Status",
            ["new", "contacted", "replied", "closed"],
            index=["new", "contacted", "replied", "closed"].index(cur_row.get("outreach_status") or "new"),
        )
        new_notes = st.text_area("Client Notes", value=cur_row.get("notes") or "", height=110)
        if st.button("💾 Save Progress", use_container_width=True):
            con.execute(
                "UPDATE leads SET outreach_status = ?, notes = ? WHERE id = ?",
                (new_status, new_notes, lead_id),
            )
            con.commit()
            st.success("Status & notes saved!")
            st.rerun()

    with c_right:
        w_stat = cur_row.get("website_status") or "none"
        problem_line = (
            "dekhlam Google Maps-e apnader bhalo review ache, kintu website-ti thikmoto khulche na."
            if w_stat == "broken"
            else "dekhlam Google Maps-e apnader darun review ache, kintu ekhono kono website nei."
        )
        sender = os.getenv("SENDER_NAME", "Toufik")
        sample_msg = (
            f"Nomoskar {cur_row['name']} team, ami {sender} bolchi. "
            f"{problem_line} Local customer-ra jate shohojei service, timing, location ar WhatsApp inquiry korte pare, "
            f"shejonno apnader jonno ekta free demo website baniye dekhate pari. Demo link-ta pathabo?"
        )
        edited_msg = st.text_area("WhatsApp / Pitch Message", value=sample_msg, height=130)

        wa_num = format_wa_number(cur_row.get("phone") or "")
        if wa_num:
            wa_url = f"https://wa.me/{wa_num}?text={urllib.parse.quote(edited_msg)}"
            st.markdown(f'<a href="{wa_url}" target="_blank" class="wa-btn">💬 Send on WhatsApp</a>', unsafe_allow_html=True)
        else:
            st.caption("Ei lead-er phone number nei.")