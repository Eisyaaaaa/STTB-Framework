import streamlit as st
import pandas as pd
import numpy as np
import sqlite3
from datetime import datetime, timedelta
import sys
import os
import json
import hmac
from html import escape
from pathlib import Path

# Dynamic path resolution to import Backend/survey.py and Backend/api.py
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'Backend')))
import survey  # Import our math scoring engine
import fyp1_data  # FYP 1 pilot responses, loaded into an empty database
import resident

# Set page configuration with a premium look
st.set_page_config(
    page_title="Sarawak Tech-Trust Barometer (STTB)",
    page_icon="https://upload.wikimedia.org/wikipedia/commons/thumb/7/7e/Flag_of_Sarawak.svg/200px-Flag_of_Sarawak.svg.png",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# ---------------------------------------------------------
# 1. SHARED COLOURS AND PAGE STYLES
# ---------------------------------------------------------
st.session_state.setdefault("theme_mode", "Light Mode")
is_dark = st.session_state["theme_mode"] == "Dark Mode"
theme_name = "dark" if is_dark else "light"
stylesheet = Path(__file__).with_name("theme.css").read_text(encoding="utf-8")
st.html(f'<style>{stylesheet}</style><span hidden class="sttb-{theme_name}"></span>')

# ---------------------------------------------------------
# 2. PDPA-COMPLIANT DATABASE ARCHITECTURE (SQLite)
# ---------------------------------------------------------
DB_FILE = os.environ.get("STTB_DB") or os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'Backend', 'sttb.db'))

def get_db_connection():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Creates tables if they do not exist."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 1. Respondents Profile Table (Anonymous)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS respondents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        age_group TEXT NOT NULL,
        gender TEXT NOT NULL,
        occupation TEXT NOT NULL,
        district TEXT NOT NULL,
        submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    
    # 2. Survey Responses Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS survey_responses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        respondent_id INTEGER UNIQUE,
        responses_json TEXT NOT NULL,
        FOREIGN KEY (respondent_id) REFERENCES respondents (id)
    )
    """)
    
    # Older pilot and imported records keep NULL when the instrument is unknown.
    cursor.execute("BEGIN IMMEDIATE")
    if "instrument_version" not in {row[1] for row in cursor.execute("PRAGMA table_info(survey_responses)")}:
        cursor.execute("ALTER TABLE survey_responses ADD COLUMN instrument_version TEXT")

    # 3. Computed Index Scores Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS computed_scores (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        respondent_id INTEGER UNIQUE,
        ps1_transparency REAL,
        ps2_ethics REAL,
        ps3_privacy REAL,
        ps4_security REAL,
        ps5_inclusion REAL,
        sttb_index REAL,
        trust_level TEXT,
        FOREIGN KEY (respondent_id) REFERENCES respondents (id)
    )
    """)
    
    # 4. Feedback & Complaints Table (Anonymized Audit Repository)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS system_feedback (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_role TEXT NOT NULL,
        category TEXT NOT NULL,
        subject TEXT NOT NULL,
        description TEXT NOT NULL,
        satisfaction INTEGER,
        submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    
    # 5. Administrative Audit Logs Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS admin_audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        action_type TEXT NOT NULL,
        details TEXT NOT NULL,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    
    conn.commit()
    conn.close()


def log_admin_action(action_type, details):
    """Inserts a new record into the admin audit logs table."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO admin_audit_logs (action_type, details)
            VALUES (?, ?)
        """, (action_type, details))
        conn.commit()
    except Exception as e:
        pass
    finally:
        conn.close()


def seed_database_if_empty():
    """Pre-seeds the database with 50 diverse respondents for realistic visualizations."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Check if system_config table exists and indicates that seeding was explicitly disabled/purged
    cursor.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='system_config'")
    if cursor.fetchone()[0] > 0:
        cursor.execute("SELECT val FROM system_config WHERE key='seeded'")
        row = cursor.fetchone()
        if row and row[0] == 'false':
            conn.close()
            return  # Do not auto-seed, the user wants a clean state!
            
    cursor.execute("SELECT COUNT(*) FROM respondents")
    count = cursor.fetchone()[0]
    
    if count > 0:
        conn.close()
        return  # Database is already populated
        
    st.info("Initializing Sarawak Tech-Trust Barometer database with pilot demographic seed data...")
    
    districts = [
        "Kuching", "Samarahan", "Serian", "Sri Aman", "Betong", 
        "Sarikei", "Sibu", "Kapit", "Mukah", "Bintulu", "Miri", "Limbang"
    ]
    age_groups = ["18-24", "25-34", "35-44", "45-54", "55-64", "65+"]
    genders = ["Male", "Female"]
    occupations = ["Student", "Civil Servant", "Private Sector", "Self-Employed", "Retired"]
    
    # Seed 65 random respondents with varying trust profiles per district
    np.random.seed(42)  # For reproducible seeding
    
    start_time = datetime.now() - timedelta(days=90)
    
    for i in range(75):
        dist = np.random.choice(districts)
        age = np.random.choice(age_groups)
        gender = np.random.choice(genders)
        occ = np.random.choice(occupations)
        
        # Determine average answer depending on location/occupation to make graphs look interesting
        # E.g., rural areas Kapit/Betong might have lower DI (Inclusion) but higher Ethics
        # Students might have higher privacy concerns
        avg_score = 3.2 # default neutral
        if dist in ["Kuching", "Miri", "Sibu"]:
            avg_score += 0.4 # Higher infrastructure, higher trust
        if dist in ["Kapit", "Betong"]:
            avg_score -= 0.3 # Rural infrastructure gaps, lower trust
        if occ == "Retired":
            avg_score -= 0.2
            
        # Generate random answers matching this profile
        answers = {}
        for q in survey.QUESTIONS:
            # Random score centered around our profile
            std_dev = 0.8
            val = int(round(np.clip(np.random.normal(avg_score, std_dev), 1, 5)))
            
            # Apply specific biases for specific variables
            # Rural areas evaluate Geographic Coverage lower
            if dist in ["Kapit", "Betong", "Limbang"] and q["variable"] == "V5.1":
                val = int(round(np.clip(val - 1.5, 1, 5)))
            # Students evaluate Privacy Resignation lower
            if occ == "Student" and q["variable"] == "V3.1":
                val = int(round(np.clip(val - 1.2, 1, 5)))
            # Security concerns are generally higher across the board
            if q["pillar"] == "P4" and q["variable"] == "V4.1":
                val = int(round(np.clip(val - 0.5, 1, 5)))
                
            answers[q["code"]] = val

        # Calculate scores
        results = survey.calculate_sttb_index(answers)
        
        # Save respondent
        sub_date = start_time + timedelta(days=float(np.random.uniform(0, 90)))
        cursor.execute("""
        INSERT INTO respondents (age_group, gender, occupation, district, submitted_at)
        VALUES (?, ?, ?, ?, ?)
        """, (age, gender, occ, dist, sub_date.strftime("%Y-%m-%d %H:%M:%S")))
        
        resp_id = cursor.lastrowid
        
        # Save responses json
        import json
        cursor.execute("""
        INSERT INTO survey_responses (respondent_id, responses_json)
        VALUES (?, ?)
        """, (resp_id, json.dumps(answers)))
        
        # Save computed scores
        cursor.execute("""
        INSERT INTO computed_scores (
            respondent_id, ps1_transparency, ps2_ethics, ps3_privacy, ps4_security, ps5_inclusion, sttb_index, trust_level
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            resp_id, 
            results["pillar_scores"]["P1"],
            results["pillar_scores"]["P2"],
            results["pillar_scores"]["P3"],
            results["pillar_scores"]["P4"],
            results["pillar_scores"]["P5"],
            results["sttb_index"],
            results["trust_evaluation"]["level"]
        ))
        
    conn.commit()
    conn.close()


def save_survey_submission(demographics, answers):
    """Saves a raw submission, calculates scores, and returns results dict."""
    required = {question["code"] for question in survey.QUESTIONS}
    if set(answers) != required or any(type(v) is not int or not 1 <= v <= 5 for v in answers.values()):
        st.error(resident.tr("Answer all 75 questions before submitting.", "Jawab semua 75 soalan sebelum menghantar."))
        return None
    if resident.DEMO:
        return survey.calculate_sttb_index(answers)
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # 1. Insert respondent
        cursor.execute("""
        INSERT INTO respondents (age_group, gender, occupation, district)
        VALUES (?, ?, ?, ?)
        """, (demographics["age"], demographics["gender"], demographics["occupation"], demographics["district"]))
        
        resp_id = cursor.lastrowid
        
        # 2. Compute index scores
        results = survey.calculate_sttb_index(answers)
        
        # 3. Save raw answers as JSON
        import json
        cursor.execute("""
        INSERT INTO survey_responses (respondent_id, responses_json, instrument_version)
        VALUES (?, ?, ?)
        """, (resp_id, json.dumps(answers), resident.INSTRUMENT))
        
        # 4. Save computed results
        cursor.execute("""
        INSERT INTO computed_scores (
            respondent_id, ps1_transparency, ps2_ethics, ps3_privacy, ps4_security, ps5_inclusion, sttb_index, trust_level
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            resp_id,
            results["pillar_scores"]["P1"],
            results["pillar_scores"]["P2"],
            results["pillar_scores"]["P3"],
            results["pillar_scores"]["P4"],
            results["pillar_scores"]["P5"],
            results["sttb_index"],
            results["trust_evaluation"]["level"]
        ))
        
        conn.commit()
        return results
    except Exception as e:
        conn.rollback()
        st.error(f"Failed to record survey submission: {e}")
        return None
    finally:
        conn.close()


# ---------------------------------------------------------
# 3. GEOGRAPHIC DATA AND MAP SETUP
# ---------------------------------------------------------
# Center coordinates of the 12 divisions of Sarawak
SARAWAK_DIVISIONS = {
    "Kuching": {"lat": 1.5533, "lon": 110.3592},
    "Samarahan": {"lat": 1.4842, "lon": 110.4988},
    "Serian": {"lat": 1.1687, "lon": 110.5692},
    "Sri Aman": {"lat": 1.2333, "lon": 111.5000},
    "Betong": {"lat": 1.4167, "lon": 111.5333},
    "Sarikei": {"lat": 2.1167, "lon": 111.5167},
    "Sibu": {"lat": 2.3000, "lon": 111.8333},
    "Kapit": {"lat": 2.0167, "lon": 112.9333},
    "Mukah": {"lat": 2.9000, "lon": 112.0833},
    "Bintulu": {"lat": 3.1667, "lon": 113.0333},
    "Miri": {"lat": 4.3833, "lon": 113.9833},
    "Limbang": {"lat": 4.7500, "lon": 115.0000}
}


# Initialize DB
init_db()
_conn = get_db_connection()
try:
    fyp1_data.load_fyp1_data(_conn)
finally:
    _conn.close()

# Initialize session state for navigation
if "page" not in st.session_state:
    st.session_state["page"] = "Home"

if "language" not in st.session_state:
    st.session_state["language"] = "English"

# Secure Hidden Admin Portal Initialization
if "admin_mode" not in st.session_state:
    st.session_state["admin_mode"] = False

# Enable admin mode securely via secret URL query parameters
if "admin" in st.query_params and st.query_params["admin"] == "true":
    st.session_state["admin_mode"] = True
elif "audit" in st.query_params and st.query_params["audit"] == "uts":
    st.session_state["admin_mode"] = True

# Normalize legacy language selections
if st.session_state.get("language") == "Bahasa Malaysia":
    st.session_state["language"] = "Bahasa Melayu"

lang = st.session_state.language
resident.navigation()
resident.demo_notice()
page = st.session_state.page

if page == "Home":
    resident.home()
elif page == "Public Survey Form":
    resident.questionnaire(SARAWAK_DIVISIONS, save_survey_submission)
elif page == "About":
    resident.about()
elif page in ("Dashboard", "Welcome & Overview"):
    conn = get_db_connection()
    try:
        resident.results(conn, SARAWAK_DIVISIONS)
    finally:
        conn.close()
elif page == "Help / Feedback":
    if lang == "Bahasa Melayu":
        st.markdown('<div class="glass-header"><h1>Meja Bantuan & Maklum Balas Sivik</h1><div class="subtitle">Pusat Aduan & Repositori Maklum Balas Tanpa Nama</div></div>', unsafe_allow_html=True)
        st.markdown("""
        <div class="glass-card">
            <h3>Maklum Balas Sokongan & Penyelarasan</h3>
            <p>Untuk menyokong penambahbaikan kualiti yang berterusan dan mematuhi piawaian audit projek tahun akhir UTS, pelajar UTS, pentadbir, dan orang awam boleh mengemukakan pertanyaan, laporan pepijat teknikal, atau cadangan penyelarasan di sini. <b>Semua maklum balas adalah tanpa nama dan dikatalogkan dengan selamat untuk semakan.</b></p>
        </div>
        """, unsafe_allow_html=True)
    else:
        st.markdown('<div class="glass-header"><h1>Help Desk & Civic Feedback</h1><div class="subtitle">Anonymized Complaint & Feedback Repository</div></div>', unsafe_allow_html=True)
        st.markdown("""
        <div class="glass-card">
            <h3>Support & Alignment Feedback</h3>
            <p>To support continuous quality improvements and comply with final year project audit standards, UTS students, administrators, and the general public can submit inquiries, technical bug reports, or alignment suggestions here. <b>All feedback is anonymous and securely cataloged for review.</b></p>
        </div>
        """, unsafe_allow_html=True)
        
    # 2-column layout for Form
    f_col1, f_col2 = st.columns(2)
    
    with f_col1:
        step1_title = "Langkah 1: Peranan Pihak Berkepentingan" if lang == "Bahasa Melayu" else "Step 1: Stakeholder Role"
        st.markdown(f"<h3 style='color:var(--accent); margin-bottom:15px;'>{step1_title}</h3>", unsafe_allow_html=True)
        
        role_lbl = "Saya menyerahkan sebagai:" if lang == "Bahasa Melayu" else "I am submitting as a:"
        role_options_en = ["General Public Respondent", "UTS Student", "UTS Academic Faculty", "System Auditor / Admin"]
        role_options_bm = ["Responden Awam", "Pelajar UTS", "Fakulti Akademik UTS", "Auditor Sistem / Pentadbir"]
        user_role_selected = st.selectbox(role_lbl, role_options_bm if lang == "Bahasa Melayu" else role_options_en, key="feedback_role")
        role_mapping = dict(zip(role_options_bm, role_options_en))
        user_role = role_mapping.get(user_role_selected, user_role_selected)
        
        cat_lbl = "Kategori Maklum Balas:" if lang == "Bahasa Melayu" else "Feedback Category:"
        cat_options_en = ["Technical Bug / Interface Error", "Data Validation / Accuracy Inquiry", "Academic Theoretical Alignment (Scott's Pillars)", "General Feature Suggestion"]
        cat_options_bm = ["Pepijat Teknikal / Ralat Antara Muka", "Pertanyaan Pengesahan Data / Ketepatan", "Penyelarasan Teori Akademik (Tonggak Scott)", "Cadangan Ciri Umum"]
        category_selected = st.selectbox(cat_lbl, cat_options_bm if lang == "Bahasa Melayu" else cat_options_en, key="feedback_category")
        cat_mapping = dict(zip(cat_options_bm, cat_options_en))
        category = cat_mapping.get(category_selected, category_selected)
        
        sat_lbl = "Penarafan Pengalaman Sistem Keseluruhan (1 = Lemah, 5 = Premium):" if lang == "Bahasa Melayu" else "Overall System Experience Rating (1 = Poor, 5 = Premium):"
        satisfaction = st.slider(sat_lbl, 1, 5, 5, key="feedback_rating")

    with f_col2:
        step2_title = "Langkah 2: Butiran Mesej" if lang == "Bahasa Melayu" else "Step 2: Message Details"
        st.markdown(f"<h3 style='color:var(--accent); margin-bottom:15px;'>{step2_title}</h3>", unsafe_allow_html=True)
        
        sub_lbl = "Subjek / Ringkasan Maklum Balas:" if lang == "Bahasa Melayu" else "Feedback Subject / Summary:"
        sub_holder = "cth. Cadangan Penyelarasan Navigasi" if lang == "Bahasa Melayu" else "e.g. Navigation Alignment Suggestion"
        subject = st.text_input(sub_lbl, placeholder=sub_holder, key="feedback_subject")
        
        desc_lbl = "Penerangan Terperinci / Aduan:" if lang == "Bahasa Melayu" else "Detailed Description / Complaint:"
        desc_holder = "Sila berikan butiran terperinci supaya pasukan pembangunan boleh menangani maklum balas anda." if lang == "Bahasa Melayu" else "Please provide exact details so the development team can address your feedback."
        description = st.text_area(desc_lbl, placeholder=desc_holder, key="feedback_desc")
        
    st.markdown("<br>", unsafe_allow_html=True)
    submit_feed_lbl = "Hantar Maklum Balas Sistem Tanpa Nama" if lang == "Bahasa Melayu" else "Submit Anonymous System Feedback"
    if st.button(submit_feed_lbl, type="primary", use_container_width=True, key="submit_feedback_btn"):
        if not subject.strip() or not description.strip():
            err_msg = "Sila isi kedua-dua ruangan Subjek dan Penerangan sebelum menyerahkan." if lang == "Bahasa Melayu" else "Please fill in both the Subject and Description fields before submitting."
            st.error(err_msg)
        else:
            if resident.DEMO:
                st.info(resident.tr("This is a demo, so your feedback was not saved.", "Ini ialah demo, jadi maklum balas anda tidak disimpan."))
            else:
                conn = get_db_connection()
                cursor = conn.cursor()
                cursor.execute("""
                INSERT INTO system_feedback (user_role, category, subject, description, satisfaction)
                VALUES (?, ?, ?, ?, ?)
                """, (user_role, category, subject, description, satisfaction))
                conn.commit()
                conn.close()
                succ_msg = "Maklum balas tanpa nama anda telah selamat dihantar! Terima kasih kerana membantu kami menambah baik Barometer Kepercayaan Teknologi Sarawak." if lang == "Bahasa Melayu" else "Your anonymous feedback has been safely submitted! Thank you for helping us improve the Sarawak Tech-Trust Barometer."
                st.success(succ_msg)
            st.balloons()


# ---------------------------------------------------------
# PAGE 6: ADMIN PANEL & CIVIC AUDITING PORTAL
# ---------------------------------------------------------
elif page == "Admin Panel":
    if lang == "Bahasa Melayu":
        st.markdown('<div class="glass-header"><h1>Portal Audit Pentadbir STTB</h1><div class="subtitle">Akses Selamat & Pengurusan Maklum Balas Pelajar UTS & Orang Awam</div></div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="glass-header"><h1>STTB Admin Audit Portal</h1><div class="subtitle">Secure Access & Management of UTS Student & Public Feedback</div></div>', unsafe_allow_html=True)

    # Password Gate
    pwd_placeholder = "Masukkan kata laluan pentadbiran..." if lang == "Bahasa Melayu" else "Enter administrative password..."
    pwd_lbl = "Pengesahan Akses Pentadbir:" if lang == "Bahasa Melayu" else "Administrator Access Verification:"
    
    col_p1, col_p2, col_p3 = st.columns([1, 2, 1])
    with col_p2:
        admin_pwd = st.text_input(pwd_lbl, type="password", placeholder=pwd_placeholder, key="admin_pwd_gate")
        
    admin_secret = os.environ.get("ADMIN_PASSWORD", "")
    if not admin_secret or not hmac.compare_digest(admin_pwd.encode(), admin_secret.encode()):
        if admin_pwd != "":
            st.error("Kata laluan tidak sah! Akses ditolak." if lang == "Bahasa Melayu" else "Invalid password! Access denied.")
        else:
            st.warning("Sila masukkan kata laluan untuk mengakses portal aduan & audit." if lang == "Bahasa Melayu" else "Please enter the password to access the complaints & auditing portal.")
            
        # Display academic information card in the gate page
        if lang == "Bahasa Melayu":
            st.markdown("""
            <div class="glass-card" style="text-align: center; border-color: var(--line);">
                <h4 style="color: var(--accent);">Akses Terperingkat Maklum Balas Civik</h4>
                <p style="font-size: 0.9rem;">Halaman ini bertujuan untuk digunakan oleh ahli fakulti UTS, penyelidik universiti, dan auditor ekonomi digital Sarawak bagi memeriksa aduan teknikal sistem, pengesahan statistik data, dan cadangan penyelarasan kerangka sosiologi.</p>
            </div>
            """, unsafe_allow_html=True)
        else:
            st.markdown("""
            <div class="glass-card" style="text-align: center; border-color: var(--line);">
                <h4 style="color: var(--accent);">Classified Civic Feedback Access</h4>
                <p style="font-size: 0.9rem;">This page is intended for UTS academic faculty members, university researchers, and Sarawak digital economy auditors to inspect technical system complaints, data accuracy verifications, and theoretical framework alignments.</p>
            </div>
            """, unsafe_allow_html=True)
    else:
        # User is authenticated!
        st.success("Akses Dibenarkan." if lang == "Bahasa Melayu" else "Access Granted.")
        
        # Lock Auditing Portal / Logout Button (Dynamic Security)
        l_col1, l_col2 = st.columns([4, 1])
        with l_col2:
            lock_label = "Kunci Portal & Keluar" if lang == "Bahasa Melayu" else "Lock Portal & Logout"
            if st.button(lock_label, type="secondary", use_container_width=True, key="lock_portal_btn"):
                st.session_state["admin_mode"] = False
                st.session_state["page"] = "Dashboard"
                st.query_params.clear()
                st.rerun()
                
        # Initialize Admin Tabs Workspace
        admin_tab_1, admin_tab_2, admin_tab_3 = st.tabs([
            "✉️ Maklum Balas Civik / Civic Feedback" if lang == "Bahasa Melayu" else "✉️ Civic Feedback & Complaints",
            "📊 Data Respon Tinjauan / Survey Responses" if lang == "Bahasa Melayu" else "📊 Survey Responses Manager",
            "🛡️ Log Audit Pentadbir / Admin Audit Logs" if lang == "Bahasa Melayu" else "🛡️ Admin Activity & Audit Logs"
        ])
        
        # ---------------------------------------------------------
        # TAB 1: CIVIC FEEDBACK WORKSPACE
        # ---------------------------------------------------------
        with admin_tab_1:
            # Load feedback data
            conn = get_db_connection()
            df_feed = pd.read_sql_query("SELECT * FROM system_feedback ORDER BY submitted_at DESC", conn)
            conn.close()
            
            total_feedback = len(df_feed)
            
            if total_feedback == 0:
                st.info("Tiada maklum balas sistem yang telah dikemukakan lagi." if lang == "Bahasa Melayu" else "No system feedback has been submitted yet.")
            else:
                # 1. KPI Panel Cards
                avg_sat = df_feed["satisfaction"].mean()
                bugs_count = len(df_feed[df_feed["category"].str.contains("Technical|Pepijat")])
                academic_count = len(df_feed[df_feed["category"].str.contains("Academic|Teori|Tonggak")])
                
                kpi_c1, kpi_c2, kpi_c3, kpi_c4 = st.columns(4)
                
                with kpi_c1:
                    title_lbl = "Jumlah Maklum Balas" if lang == "Bahasa Melayu" else "Total Feedback Entries"
                    st.markdown(f"""
                    <div class="glass-card" style="text-align: center; padding: 15px;">
                        <div class="metric-label">{title_lbl}</div>
                        <div class="metric-value" style="font-size: 2.2rem;">{total_feedback}</div>
                    </div>
                    """, unsafe_allow_html=True)
                    
                with kpi_c2:
                    title_lbl = "Purata Kepuasan" if lang == "Bahasa Melayu" else "Avg System Rating"
                    st.markdown(f"""
                    <div class="glass-card" style="text-align: center; padding: 15px;">
                        <div class="metric-label">{title_lbl}</div>
                        <div class="metric-value" style="font-size: 2.2rem; color: var(--accent);">{avg_sat:.2f}/5.00</div>
                    </div>
                    """, unsafe_allow_html=True)
                    
                with kpi_c3:
                    title_lbl = "Laporan Pepijat/Ralat" if lang == "Bahasa Melayu" else "Bug Reports"
                    st.markdown(f"""
                    <div class="glass-card" style="text-align: center; padding: 15px;">
                        <div class="metric-label">{title_lbl}</div>
                        <div class="metric-value" style="font-size: 2.2rem; color: var(--warning);">{bugs_count}</div>
                    </div>
                    """, unsafe_allow_html=True)
                    
                with kpi_c4:
                    title_lbl = "Penyelarasan Akademik" if lang == "Bahasa Melayu" else "Academic Inquiries"
                    st.markdown(f"""
                    <div class="glass-card" style="text-align: center; padding: 15px;">
                        <div class="metric-label">{title_lbl}</div>
                        <div class="metric-value" style="font-size: 2.2rem; color: var(--accent);">{academic_count}</div>
                    </div>
                    """, unsafe_allow_html=True)
                    
                st.markdown("<br>", unsafe_allow_html=True)
                
                # 2. Main Double-Column Layout
                d_col1, d_col2 = st.columns([3, 2])
                
                with d_col1:
                    st.subheader("Carian & Tapis Senarai Maklum Balas" if lang == "Bahasa Melayu" else "Search & Filter Feedback Submissions")
                    
                    # Filters
                    f_role_lbl = "Tapis Peranan:" if lang == "Bahasa Melayu" else "Filter Role:"
                    f_cat_lbl = "Tapis Kategori:" if lang == "Bahasa Melayu" else "Filter Category:"
                    
                    roles_available = sorted(list(df_feed["user_role"].unique()))
                    cats_available = sorted(list(df_feed["category"].unique()))
                    
                    sf_col1, sf_col2 = st.columns(2)
                    with sf_col1:
                        selected_roles = st.multiselect(f_role_lbl, roles_available, default=roles_available)
                    with sf_col2:
                        selected_cats = st.multiselect(f_cat_lbl, cats_available, default=cats_available)
                        
                    # Apply filter
                    filtered_df = df_feed[
                        df_feed["user_role"].isin(selected_roles) & 
                        df_feed["category"].isin(selected_cats)
                    ]
                    
                    # Display DataFrame
                    st.markdown(f"<div style='font-size: 0.9rem; margin-bottom: 10px; color:#888;'>Hasil carian: {len(filtered_df)} entri</div>", unsafe_allow_html=True)
                    
                    display_cols = ["id", "user_role", "category", "subject", "satisfaction", "submitted_at"]
                    renamed_df = filtered_df[display_cols].copy()
                    if lang == "Bahasa Melayu":
                        renamed_df.columns = ["ID", "Peranan", "Kategori", "Subjek Mesej", "Kepuasan", "Tarikh Dihantar"]
                    else:
                        renamed_df.columns = ["ID", "Stakeholder Role", "Feedback Category", "Subject / Summary", "Rating", "Submitted At"]
                        
                    st.dataframe(renamed_df, use_container_width=True, hide_index=True)
                    
                with d_col2:
                    st.subheader("Panel Perincian & Penyelesaian" if lang == "Bahasa Melayu" else "Feedback Detail & Resolution Panel")
                    
                    if len(filtered_df) == 0:
                        st.info("Tiada padanan dijumpai untuk kriteria tapis semasa." if lang == "Bahasa Melayu" else "No matching entries found for current filters.")
                    else:
                        select_lbl = "Pilih ID entri untuk audit perperincian:" if lang == "Bahasa Melayu" else "Select entry ID to audit details:"
                        selected_id = st.selectbox(select_lbl, filtered_df["id"].tolist())
                        
                        # Fetch selected record
                        record = filtered_df[filtered_df["id"] == selected_id].iloc[0]
                        
                        # Display clean card
                        st.markdown(f"""
                        <div class="glass-card" style="border-left: 5px solid var(--gold);">
                            <h4 style="margin: 0 0 5px 0; color: var(--accent);">{escape(str(record['subject']))}</h4>
                            <div style="font-size: 0.8rem; color: var(--text-dim); margin-bottom: 15px;">
                                ID: #{record['id']} | {escape(str(record['submitted_at']))} <br>
                                <b>Peranan:</b> {escape(str(record['user_role']))} <br>
                                <b>Kategori:</b> {escape(str(record['category']))}
                            </div>
                            <p style="font-size: 0.95rem; border-top: 1px solid rgba(255,199,44,0.15); padding-top: 15px;">
                                {escape(str(record['description']))}
                            </p>
                            <div style="margin-top: 15px; font-weight: bold; color: var(--accent);">
                                Skor Penarafan Sistem: {"⭐" * record['satisfaction']} ({record['satisfaction']}/5)
                            </div>
                        </div>
                        """, unsafe_allow_html=True)
                        
                        # Delete action
                        res_btn = "Tandakan Selesai & Padam Aduan" if lang == "Bahasa Melayu" else "Mark Resolved & Purge Entry"
                        if st.button(res_btn, type="primary", use_container_width=True, key=f"del_feed_{selected_id}"):
                            conn = get_db_connection()
                            cursor = conn.cursor()
                            cursor.execute("DELETE FROM system_feedback WHERE id = ?", (int(selected_id),))
                            conn.commit()
                            conn.close()
                            
                            # Log Action
                            log_admin_action(
                                "Delete Feedback", 
                                f"Deleted system feedback entry ID {selected_id} (subject: '{record['subject']}')"
                            )
                            
                            succ_purge = "Aduan berjaya diselesaikan dan dipadamkan daripada pangkalan data!" if lang == "Bahasa Melayu" else "Feedback entry resolved and purged from the database successfully!"
                            st.success(succ_purge)
                            st.rerun()
                            
                # 3. Quick Visual Breakdown Charts
                st.markdown("<br><hr style='border:0; border-top:1px solid rgba(255,255,255,0.15);'><br>", unsafe_allow_html=True)
                st.subheader("Pecahan Statistik Maklum Balas" if lang == "Bahasa Melayu" else "Statistical Feedback Breakdown")
                
                c_chart1, c_chart2 = st.columns(2)
                with c_chart1:
                    # Category counts chart
                    cat_counts = df_feed["category"].value_counts().reset_index()
                    cat_counts.columns = ["Kategori" if lang == "Bahasa Melayu" else "Category", "Jumlah" if lang == "Bahasa Melayu" else "Count"]
                    st.bar_chart(data=cat_counts, x="Kategori" if lang == "Bahasa Melayu" else "Category", y="Jumlah" if lang == "Bahasa Melayu" else "Count", color="#D9A541")
                    
                with c_chart2:
                    # Satisfaction frequency chart
                    sat_counts = df_feed["satisfaction"].value_counts().reset_index()
                    sat_counts.columns = ["Skor" if lang == "Bahasa Melayu" else "Score", "Jumlah" if lang == "Bahasa Melayu" else "Count"]
                    st.bar_chart(data=sat_counts, x="Skor" if lang == "Bahasa Melayu" else "Score", y="Jumlah" if lang == "Bahasa Melayu" else "Count", color="#0F625D")

            # 4. Database Administration Panel
            st.markdown("<br><hr style='border:0; border-top:1px solid rgba(255,255,255,0.15);'><br>", unsafe_allow_html=True)
            if lang == "Bahasa Melayu":
                st.markdown("""
                <div style="padding: 10px; border-left: 3px solid #DA291C;">
                    <h4 style="color:var(--accent); margin: 0 0 10px 0;">Panel Pentadbiran Pangkalan Data</h4>
                    <p style="font-size:0.85rem; color:var(--text-muted); margin:0 0 15px 0;">
                        Untuk memindahkan kerangka kerja ini daripada fasa penilaian rintisan kepada pengumpulan data akademik dunia sebenar, anda boleh memadamkan semua rekod olok-olok pra-pemuatan di sini. Ini akan mengosongkan pangkalan data sepenuhnya kepada sifar penyerahan dan menghentikan enjin pemuatan automatik secara kekal.
                    </p>
                </div>
                """, unsafe_allow_html=True)
            else:
                st.markdown("""
                <div style="padding: 10px; border-left: 3px solid #DA291C;">
                    <h4 style="color:var(--accent); margin: 0 0 10px 0;">Database Administration Panel</h4>
                    <p style="font-size:0.85rem; color:var(--text-muted); margin:0 0 15px 0;">
                        To transition this framework from the pilot evaluation phase to real-world academic data collection, you can purge all pre-seeded mock records here. This will clear the database entirely to a 0-submission slate and permanently stop the automated seed engine.
                    </p>
                </div>
                """, unsafe_allow_html=True)
            
            purge_btn_lbl = "Padam Semua Rekod Pangkalan Data Rintisan" if lang == "Bahasa Melayu" else "Purge All Pilot Database Records"
            if st.button(purge_btn_lbl, type="secondary", use_container_width=True, key="admin_purge_btn"):
                conn = get_db_connection()
                cursor = conn.cursor()
                cursor.execute("DELETE FROM respondents")
                cursor.execute("DELETE FROM survey_responses")
                cursor.execute("DELETE FROM computed_scores")
                cursor.execute("CREATE TABLE IF NOT EXISTS system_config (key TEXT UNIQUE, val TEXT)")
                cursor.execute("INSERT OR REPLACE INTO system_config (key, val) VALUES ('seeded', 'false')")
                conn.commit()
                conn.close()
                
                # Log action
                log_admin_action("Purge Database", "Purged all pre-seeded pilot database records and respondents")
                
                succ_purge = "Pangkalan data berjaya dipadamkan kepada keadaan bersih! Mengarah semula..." if lang == "Bahasa Melayu" else "Database successfully purged to a clean state! Redirecting..."
                st.success(succ_purge)
                st.session_state["page"] = "Dashboard"
                st.rerun()

        # ---------------------------------------------------------
        # TAB 2: SURVEY RESPONSES WORKSPACE (Auditing & Deleting & CSV Load)
        # ---------------------------------------------------------
        with admin_tab_2:
            st.subheader("Pengurusan Data Respon Tinjauan" if lang == "Bahasa Melayu" else "Survey Response Data Auditing")
            
            # Load all survey respondents
            conn = get_db_connection()
            df_resp = pd.read_sql_query("""
                SELECT r.id, r.age_group, r.gender, r.occupation, r.district, r.submitted_at, c.sttb_index, c.trust_level
                FROM respondents r
                LEFT JOIN computed_scores c ON r.id = c.respondent_id
                ORDER BY r.id DESC
            """, conn)
            conn.close()
            
            total_resp = len(df_resp)
            st.markdown(f"<div style='font-size: 1.1rem; font-weight: bold; margin-bottom: 10px;'>Jumlah Penyerahan Tinjauan: {total_resp} entri</div>", unsafe_allow_html=True)
            
            if total_resp == 0:
                st.info("Tiada respon tinjauan dalam pangkalan data lagi." if lang == "Bahasa Melayu" else "No survey responses found in the database.")
            else:
                # Layout
                dm_col1, dm_col2 = st.columns([3, 2])
                
                with dm_col1:
                    # Filter Controls
                    st.markdown("#### Carian & Tapis Respon" if lang == "Bahasa Melayu" else "#### Search & Filter Responses")
                    f_col_div, f_col_age = st.columns(2)
                    with f_col_div:
                        districts_avail = ["All"] + sorted(list(df_resp["district"].dropna().unique()))
                        selected_dist = st.selectbox("Tapis Bahagian / District:" if lang == "Bahasa Melayu" else "Filter Sarawak Division:", districts_avail)
                    with f_col_age:
                        ages_avail = ["All"] + sorted(list(df_resp["age_group"].dropna().unique()))
                        selected_age = st.selectbox("Tapis Kumpulan Umur / Age Group:" if lang == "Bahasa Melayu" else "Filter Age Group:", ages_avail)
                        
                    # Apply filter
                    filtered_resp = df_resp.copy()
                    if selected_dist != "All":
                        filtered_resp = filtered_resp[filtered_resp["district"] == selected_dist]
                    if selected_age != "All":
                        filtered_resp = filtered_resp[filtered_resp["age_group"] == selected_age]
                        
                    # Display Dataframe
                    disp_resp_df = filtered_resp.copy()
                    if lang == "Bahasa Melayu":
                        disp_resp_df.columns = ["Responden ID", "Kumpulan Umur", "Jantina", "Pekerjaan", "Bahagian", "Tarikh Hantar", "Indeks STTB", "Tahap Kepercayaan"]
                    else:
                        disp_resp_df.columns = ["Respondent ID", "Age Group", "Gender", "Occupation", "Sarawak Division", "Submitted At", "STTB Index", "Trust Level"]
                        
                    st.dataframe(disp_resp_df, use_container_width=True, hide_index=True)
                    
                with dm_col2:
                    st.markdown("#### Audit & Pemadaman Respon" if lang == "Bahasa Melayu" else "#### Response Auditor & Individual Purge")
                    
                    audit_resp_id = st.selectbox(
                        "Pilih ID Responden untuk diaudit / Select Respondent ID to audit:" if lang == "Bahasa Melayu" else "Select Respondent ID for details & purge:",
                        filtered_resp["id"].tolist()
                    )
                    
                    if audit_resp_id:
                        selected_resp = filtered_resp[filtered_resp["id"] == audit_resp_id].iloc[0]
                        
                        # Load raw answers
                        conn = get_db_connection()
                        cursor = conn.cursor()
                        cursor.execute("SELECT responses_json FROM survey_responses WHERE respondent_id = ?", (int(audit_resp_id),))
                        row_json = cursor.fetchone()
                        conn.close()
                        
                        # Extract demographics safely to avoid f-string nested key syntax issues
                        resp_id_val = selected_resp['id']
                        resp_date_val = selected_resp['submitted_at']
                        resp_age_val = selected_resp['age_group']
                        resp_gender_val = selected_resp['gender']
                        resp_occ_val = selected_resp['occupation']
                        resp_dist_val = selected_resp['district']
                        resp_sttb_val = float(selected_resp['sttb_index']) if pd.notnull(selected_resp['sttb_index']) else 0.0
                        formatted_sttb_val = f"{resp_sttb_val:.2f}"
                        resp_level_val = selected_resp['trust_level']
                        
                        # Display clean card
                        st.markdown(f"""
                        <div class="glass-card" style="border-left: 5px solid var(--accent);">
                            <h4 style="margin: 0 0 5px 0; color: var(--accent);">Responden #{resp_id_val}</h4>
                            <div style="font-size: 0.8rem; color: var(--text-dim); margin-bottom: 10px;">
                                <b>Tarikh:</b> {resp_date_val} <br>
                                <b>Kumpulan Umur:</b> {resp_age_val} | <b>Jantina:</b> {resp_gender_val} <br>
                                <b>Pekerjaan:</b> {resp_occ_val} | <b>Bahagian:</b> {resp_dist_val}
                            </div>
                            <div style="font-size: 1rem; font-weight: bold; margin-top: 10px; color:var(--accent);">
                                Skor Indeks STTB: {formatted_sttb_val} ({resp_level_val})
                            </div>
                        </div>
                        """, unsafe_allow_html=True)
                        
                        # Expand raw answers json preview
                        if row_json:
                            try:
                                answers_dict = json.loads(row_json[0])
                                with st.expander("Pratonton Jawapan Mentah (Raw Answers)" if lang == "Bahasa Melayu" else "View Raw Answers JSON"):
                                    st.json(answers_dict)
                            except Exception:
                                pass
                                
                        # Delete action
                        del_btn_lbl = f"Padam Data Responden #{audit_resp_id} Secara Kekal" if lang == "Bahasa Melayu" else f"Permanently Delete Respondent #{audit_resp_id} Data"
                        
                        if st.button(del_btn_lbl, type="primary", use_container_width=True, key=f"del_resp_{audit_resp_id}"):
                            conn = get_db_connection()
                            cursor = conn.cursor()
                            cursor.execute("DELETE FROM respondents WHERE id = ?", (int(audit_resp_id),))
                            cursor.execute("DELETE FROM survey_responses WHERE respondent_id = ?", (int(audit_resp_id),))
                            cursor.execute("DELETE FROM computed_scores WHERE respondent_id = ?", (int(audit_resp_id),))
                            conn.commit()
                            conn.close()
                            
                            # Log action
                            log_admin_action(
                                "Delete Respondent Data", 
                                f"Deleted individual respondent ID {audit_resp_id} (demographics: {selected_resp['age_group']}, {selected_resp['gender']}, {selected_resp['occupation']}, {selected_resp['district']})"
                            )
                            
                            succ_del = f"Responden #{audit_resp_id} berjaya dipadamkan daripada pangkalan data!" if lang == "Bahasa Melayu" else f"Respondent #{audit_resp_id} successfully deleted from the database!"
                            st.success(succ_del)
                            st.rerun()
                            
            # 4. External Data Import Panel (Google Form CSV Loader)
            st.markdown("<br><hr style='border:0; border-top:1px solid rgba(255,255,255,0.15);'><br>", unsafe_allow_html=True)
            csv_import_title = "Pemuat Data Tinjauan Luaran (.csv)" if lang == "Bahasa Melayu" else "External CSV Survey Data Loader (.csv)"
            st.subheader(csv_import_title)
            
            if lang == "Bahasa Melayu":
                st.markdown("""
                <div class="glass-card" style="border-left: 3px solid var(--gold);">
                    <p><b>Muat Naik Data Tinjauan Google Form:</b> Jika anda mengumpul data menggunakan Google Form luar, anda boleh mengimport entri di sini. Pemuat menyokong pemetaan lajur automatik atau manual untuk disesuaikan dengan soalan mini-tinjauan anda.</p>
                </div>
                """, unsafe_allow_html=True)
            else:
                st.markdown("""
                <div class="glass-card" style="border-left: 3px solid var(--gold);">
                    <p><b>Upload Google Form Survey Data:</b> If you collected responses via an external Google Form, you can import them here. The loader supports automatic detection or manual column mapping for the 15 mini-survey questions.</p>
                </div>
                """, unsafe_allow_html=True)
                
            uploaded_file = st.file_uploader(
                "Pilih fail CSV tinjauan..." if lang == "Bahasa Melayu" else "Choose survey CSV file...", 
                type=["csv"],
                key="survey_csv_uploader"
            )
            
            if uploaded_file is not None:
                try:
                    import pandas as pd
                    import io
                    import json
                    import re
                    
                    df_upload = pd.read_csv(uploaded_file)
                    st.success("Fail berjaya dimuat naik!" if lang == "Bahasa Melayu" else "File uploaded successfully!")
                    
                    # Display preview
                    st.write("Pratonton Data (5 Baris Pertama):" if lang == "Bahasa Melayu" else "Data Preview (First 5 Rows):")
                    st.dataframe(df_upload.head(), use_container_width=True)
                    
                    # Mapping Column Options
                    all_columns = df_upload.columns.tolist()
                    
                    # Auto-detect defaults
                    def auto_detect(keywords, default):
                        for col in all_columns:
                            col_l = col.lower()
                            if any(k in col_l for k in keywords):
                                return col
                        return default
                        
                    age_col_detected = auto_detect(["age", "umur", "kumpulan"], all_columns[0] if all_columns else None)
                    gender_col_detected = auto_detect(["gender", "jantina", "sex"], all_columns[1] if len(all_columns) > 1 else None)
                    occ_col_detected = auto_detect(["occup", "pekerj", "role"], all_columns[2] if len(all_columns) > 2 else None)
                    dist_col_detected = auto_detect(["dist", "divis", "bahag", "kawasa"], all_columns[3] if len(all_columns) > 3 else None)
                    
                    # Show mapping controls
                    st.markdown("---")
                    st.markdown("#### Pemetaan Lajur Demografi" if lang == "Bahasa Melayu" else "#### Demographic Column Mapping")
                    
                    col_dm1, col_dm2, col_dm3, col_dm4 = st.columns(4)
                    with col_dm1:
                        age_col = st.selectbox("Umur / Age Group:" if lang == "Bahasa Melayu" else "Age Group:", all_columns, index=all_columns.index(age_col_detected) if age_col_detected in all_columns else 0)
                    with col_dm2:
                        gender_col = st.selectbox("Jantina / Gender:" if lang == "Bahasa Melayu" else "Gender:", all_columns, index=all_columns.index(gender_col_detected) if gender_col_detected in all_columns else 0)
                    with col_dm3:
                        occ_col = st.selectbox("Pekerjaan / Occupation:" if lang == "Bahasa Melayu" else "Occupation:", all_columns, index=all_columns.index(occ_col_detected) if occ_col_detected in all_columns else 0)
                    with col_dm4:
                        dist_col = st.selectbox("Bahagian / Division:" if lang == "Bahasa Melayu" else "Division:", all_columns, index=all_columns.index(dist_col_detected) if dist_col_detected in all_columns else 0)
                        
                    st.markdown("---")
                    st.markdown("#### Pemetaan 15 Soalan Mini-Tinjauan" if lang == "Bahasa Melayu" else "#### 15 Mini-Survey Questions Mapping")
                    
                    mini_q_codes = [
                        "TA1.2", "TA2.2", "TA3.3",  # P1
                        "ER1.3", "ER2.1", "ER3.1",  # P2
                        "PC1.2", "PC2.1", "PC3.1",  # P3
                        "SR1.1", "SR2.2", "SR3.4",  # P4
                        "DI1.1", "DI2.3", "DI3.3"   # P5
                    ]
                    
                    mapped_q_cols = {}
                    
                    q_hints = {
                        "TA1.2": "P1-Ketelusan (Information Transparency)",
                        "TA2.2": "P1-Kebolehcapaian (Accessibility of Platforms)",
                        "TA3.3": "P1-Sidq (Truthfulness of Channels)",
                        "ER1.3": "P2-Algorithmic Bias (Bias Algoritma)",
                        "ER2.1": "P2-Accountability (Kewalihan/Stewardship)",
                        "ER3.1": "P2-Amanah (Trustworthiness of Intent)",
                        "PC1.2": "P3-Privacy Resignation (Kepasrahan Privasi)",
                        "PC2.1": "P3-Tajassus (Unauthorized Surveillance)",
                        "PC3.1": "P3-Haya (Identity Theft Protection)",
                        "SR1.1": "P4-System Vulnerability (Kerapuhan Sistem)",
                        "SR2.2": "P4-Service Disruption (Gangguan Perkhidmatan)",
                        "SR3.4": "P4-Itqan (Software Integration Integrity)",
                        "DI1.1": "P5-Geographic Coverage (Liputan Geografi)",
                        "DI2.3": "P5-Digital Literacy (Sokongan Literasi)",
                        "DI3.3": "P5-Adl (Inclusivity for Marginalized)"
                    }
                    
                    st.info("Penyelaras lajur automatik telah dijalankan berdasarkan nama soalan." if lang == "Bahasa Melayu" else "Automated column mapping performed based on question codes/texts.")
                    
                    q_cols_layout = st.columns(3)
                    
                    for idx, q_code in enumerate(mini_q_codes):
                        col_idx = idx % 3
                        q_detected = None
                        for col in all_columns:
                            if q_code.lower() in col.lower() or f"q{idx+1}" in col.lower():
                                q_detected = col
                                break
                        if not q_detected and len(all_columns) > 4 + idx:
                            q_detected = all_columns[4 + idx]
                            
                        with q_cols_layout[col_idx]:
                            mapped_q_cols[q_code] = st.selectbox(
                                f"{q_code} - {q_hints[q_code]}:", 
                                all_columns, 
                                index=all_columns.index(q_detected) if q_detected in all_columns else (4 + idx if 4 + idx < len(all_columns) else 0),
                                key=f"csv_map_{q_code}"
                            )
                            
                    st.markdown("---")
                    import_btn_lbl = f"Import {len(df_upload)} Entri Tinjauan ke Pangkalan Data" if lang == "Bahasa Melayu" else f"Import {len(df_upload)} Survey Entries into Database"
                    
                    if st.button(import_btn_lbl, type="primary", use_container_width=True, key="process_csv_import"):
                        conn = get_db_connection()
                        cursor = conn.cursor()
                        
                        success_count = 0
                        error_count = 0
                        
                        for idx_row, row in df_upload.iterrows():
                            try:
                                raw_age = str(row[age_col]).strip()
                                raw_gender = str(row[gender_col]).strip()
                                raw_occ = str(row[occ_col]).strip()
                                raw_dist = str(row[dist_col]).strip()
                                
                                age_val = "18-24"
                                if "25" in raw_age or "30" in raw_age:
                                    age_val = "25-34"
                                elif "35" in raw_age or "40" in raw_age:
                                    age_val = "35-44"
                                elif "45" in raw_age or "50" in raw_age:
                                    age_val = "45-54"
                                elif "55" in raw_age or "60" in raw_age:
                                    age_val = "55-64"
                                elif "65" in raw_age or "+" in raw_age:
                                    age_val = "65+"
                                    
                                gender_val = "Male"
                                if "fem" in raw_gender.lower() or "peremp" in raw_gender.lower() or "wita" in raw_gender.lower():
                                    gender_val = "Female"
                                    
                                occ_val = "Student"
                                occ_lower = raw_occ.lower()
                                if "civil" in occ_lower or "kerajaan" in occ_lower or "awam" in occ_lower:
                                    occ_val = "Civil Servant"
                                elif "swasta" in occ_lower or "private" in occ_lower or "corpor" in occ_lower:
                                    occ_val = "Private Sector"
                                elif "self" in occ_lower or "sendiri" in occ_lower or "freelance" in occ_lower:
                                    occ_val = "Self-Employed"
                                elif "retired" in occ_lower or "pesara" in occ_lower:
                                    occ_val = "Retired"
                                elif "unemploy" in occ_lower or "tidak bekerja" in occ_lower or "penganggur" in occ_lower:
                                    occ_val = "Unemployed"
                                    
                                dist_val = "Others"
                                for d_name in SARAWAK_DIVISIONS.keys():
                                    if d_name.lower() in raw_dist.lower():
                                        dist_val = d_name
                                        break
                                        
                                mini_answers = {}
                                for q_code, csv_col in mapped_q_cols.items():
                                    raw_val = row[csv_col]
                                    try:
                                        if isinstance(raw_val, str):
                                            digits = re.findall(r'\d', raw_val)
                                            if digits:
                                                val = int(digits[0])
                                            else:
                                                val_l = raw_val.lower()
                                                if "strongly disagree" in val_l or "sangat tidak" in val_l:
                                                    val = 1
                                                elif "strongly agree" in val_l or "sangat setuju" in val_l:
                                                    val = 5
                                                elif "disagree" in val_l or "tidak setuju" in val_l:
                                                    val = 2
                                                elif "agree" in val_l or "setuju" in val_l:
                                                    val = 4
                                                else:
                                                    val = 3
                                        else:
                                            val = int(raw_val)
                                            
                                        val = max(1, min(5, val))
                                    except Exception:
                                        val = 3
                                    mini_answers[q_code] = val
                                    
                                survey_answers = {}
                                variables_featured = [
                                    "TA1.2", "TA2.2", "TA3.3",
                                    "ER1.3", "ER2.1", "ER3.1",
                                    "PC1.2", "PC2.1", "PC3.1",
                                    "SR1.1", "SR2.2", "SR3.4",
                                    "DI1.1", "DI2.3", "DI3.3"
                                ]
                                for q in survey.QUESTIONS:
                                    q_code = q["code"]
                                    if q_code in mini_answers:
                                        survey_answers[q_code] = mini_answers[q_code]
                                    else:
                                        rep_code = [c for c in variables_featured if c.startswith(q_code[:3])][0]
                                        survey_answers[q_code] = mini_answers[rep_code]
                                        
                                cursor.execute("""
                                INSERT INTO respondents (age_group, gender, occupation, district)
                                VALUES (?, ?, ?, ?)
                                """, (age_val, gender_val, occ_val, dist_val))
                                resp_id = cursor.lastrowid
                                
                                results = survey.calculate_sttb_index(survey_answers)
                                
                                cursor.execute("""
                                INSERT INTO survey_responses (respondent_id, responses_json, instrument_version)
                                VALUES (?, ?, ?)
                                """, (resp_id, json.dumps(survey_answers), resident.RAPID_INSTRUMENT))
                                
                                cursor.execute("""
                                INSERT INTO computed_scores (
                                    respondent_id, ps1_transparency, ps2_ethics, ps3_privacy, ps4_security, ps5_inclusion, sttb_index, trust_level
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                                """, (
                                    resp_id,
                                    results["pillar_scores"]["P1"],
                                    results["pillar_scores"]["P2"],
                                    results["pillar_scores"]["P3"],
                                    results["pillar_scores"]["P4"],
                                    results["pillar_scores"]["P5"],
                                    results["sttb_index"],
                                    results["trust_evaluation"]["level"]
                                ))
                                success_count += 1
                            except Exception as e:
                                error_count += 1
                                continue
                                
                        conn.commit()
                        conn.close()
                        
                        # Log Action
                        log_admin_action(
                            "CSV Import", 
                            f"Imported {success_count} survey responses from CSV file (errors: {error_count})"
                        )
                        
                        st.success(
                            f"Proses import CSV selesai! {success_count} rekod berjaya diimport. {error_count} ralat dikesan." 
                            if lang == "Bahasa Melayu" else 
                            f"CSV import completed! {success_count} records successfully imported. {error_count} errors encountered."
                        )
                        st.rerun()
                        
                except Exception as e:
                    st.error(f"Gagal memproses fail CSV: {str(e)}" if lang == "Bahasa Melayu" else f"Failed to process CSV file: {str(e)}")

        # ---------------------------------------------------------
        # TAB 3: ADMIN ACTIVITY & AUDIT LOGS Trail Viewer
        # ---------------------------------------------------------
        with admin_tab_3:
            st.subheader("Log Audit & Aktiviti Pentadbiran" if lang == "Bahasa Melayu" else "Administrative Activity & Audit Trail")
            
            st.markdown(
                "<p style='font-size:0.9rem; color:var(--text-muted);'>Sebagai sebahagian daripada keperluan pematuhan audit UTS, semua tindakan pentadbir dipantau dan disimpan secara kekal dalam log sejarah ini untuk rujukan masa hadapan.</p>"
                if lang == "Bahasa Melayu" else
                "<p style='font-size:0.9rem; color:var(--text-muted);'>As part of UTS research audit compliance requirements, all administrative actions are securely tracked and logged below for historical validation and activity monitoring.</p>",
                unsafe_allow_html=True
            )
            
            # Load Audit Logs
            conn = get_db_connection()
            df_audit = pd.read_sql_query("SELECT id, action_type, details, timestamp FROM admin_audit_logs ORDER BY timestamp DESC", conn)
            conn.close()
            
            total_actions = len(df_audit)
            st.markdown(f"<div style='font-size: 1.1rem; font-weight: bold; margin-bottom: 10px;'>Jumlah Rekod Aktiviti Pentadbiran: {total_actions} tindakan</div>", unsafe_allow_html=True)
            
            if total_actions == 0:
                st.info("Tiada rekod aktiviti pentadbiran yang didokumenkan lagi." if lang == "Bahasa Melayu" else "No administrative activities recorded in the system yet.")
            else:
                # Add action type filter
                action_types_avail = ["All"] + sorted(list(df_audit["action_type"].unique()))
                selected_action_type = st.selectbox(
                    "Tapis Tindakan / Filter Action Type:" if lang == "Bahasa Melayu" else "Filter by Activity Type:",
                    action_types_avail
                )
                
                filtered_audit = df_audit.copy()
                if selected_action_type != "All":
                    filtered_audit = filtered_audit[filtered_audit["action_type"] == selected_action_type]
                    
                # Format DF
                disp_audit_df = filtered_audit.copy()
                if lang == "Bahasa Melayu":
                    disp_audit_df.columns = ["Log ID", "Jenis Tindakan", "Butiran Terperinci", "Masa Kejadian"]
                else:
                    disp_audit_df.columns = ["Log ID", "Action Type", "Detailed Summary", "Timestamp"]
                    
                st.dataframe(disp_audit_df, use_container_width=True, hide_index=True)
                
                # Provide CSV Download compliance button
                csv_data = filtered_audit.to_csv(index=False).encode('utf-8')
                dl_lbl = "Muat Turun Log Audit (.csv)" if lang == "Bahasa Melayu" else "Download Official Audit Log (.csv)"
                st.download_button(
                    label=dl_lbl,
                    data=csv_data,
                    file_name="sttb_admin_audit_logs.csv",
                    mime="text/csv",
                    use_container_width=True,
                    key="download_audit_logs_btn"
                )
