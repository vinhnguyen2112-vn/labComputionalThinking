import time
import streamlit as st
import pyrebase
import firebase_admin
import requests
from datetime import datetime, timezone
from firebase_admin import credentials, firestore
from ollama import Client
from streamlit_extras.stylable_container import stylable_container

# [THAY ĐỔI] — đổi title & icon cho đúng app du lịch
st.set_page_config(page_title="AI Travel Planner", page_icon="✈️", layout="wide")

# [THAY ĐỔI] — vẫn giữ model và client Ollama
MODEL = "gpt-oss:20b"
client = Client(host="https://yqjnh-34-50-172-254.a.free.pinggy.link")

# ───────────────────────────────────────────────
# FIREBASE SETUP — giữ nguyên logic ban đầu
# ───────────────────────────────────────────────
@st.cache_resource
def get_firebase_clients():
    firebase_cfg = st.secrets["firebase_client"]
    firebase_app = pyrebase.initialize_app(firebase_cfg)
    auth = firebase_app.auth()

    if not firebase_admin._apps:
        cred = credentials.Certificate(dict(st.secrets["firebase_admin"]))
        firebase_admin.initialize_app(cred)
    db = firestore.client()
    return auth, db

auth, db = get_firebase_clients()

# ───────────────────────────────────────────────
# 🔐 LOGIN / SIGNUP (tối giản & UI gọn hơn)
# ───────────────────────────────────────────────
# 🟩 [THAY ĐỔI] — bỏ form chat cũ, chỉ giữ login & signup đơn giản
def login_form():
    st.subheader("Login to plan your trip!")
    email = st.text_input("Email")
    password = st.text_input("Enter your password", type="password")
    if st.button("Login"):
        try:
            user = auth.sign_in_with_email_and_password(email, password)
            st.session_state.user = {
                "email": email,
                "uid": user["localId"],
                "idToken": user["idToken"],
            }
            st.success("Successfully Login!")
            st.rerun()
        except Exception as e:
            st.error(f"Login error: {e}")

    if st.button("Dont have an account. Sign up now!"):
        st.session_state.show_signup = True
        st.rerun()

def signup_form():
    st.subheader("Sign up")
    email = st.text_input("Email")
    password = st.text_input("Password (≥6 characters)", type="password")
    if st.button("Create an account"):
        try:
            auth.create_user_with_email_and_password(email, password)
            st.success("Sign up successfully. Pls login now!")
            st.session_state.show_signup = False
            st.rerun()
        except Exception as e:
            st.error(f"Sign up error: {e}")

    if st.button("Back"):
        st.session_state.show_signup = False
        st.rerun()

# ───────────────────────────────────────────────
# LLM FUNCTION — sinh lịch trình du lịch
# ───────────────────────────────────────────────
# [THAY ĐỔI LỚN NHẤT] — thay vì chat, giờ gửi prompt yêu cầu sinh itinerary
def generate_itinerary(origin, destination, start_date, end_date, interests, pace):
    prompt = f"""
    Generate a detailed day-by-day travel itinerary for a trip.
    From: {origin}
    To: {destination}
    Dates: {start_date} to {end_date}
    Interests: {', '.join(interests)}
    Pace: {pace}
    The itinerary should include Morning, Afternoon, and Evening plans with short explanations.
    """

    try:
        response = client.chat(model=MODEL, messages=[{"role": "user", "content": prompt}])
        return response["message"]["content"]
    except requests.RequestException as e:
        return f"Lỗi khi gọi Ollama API: {e}"

# ───────────────────────────────────────────────
# FIREBASE HISTORY — lưu và load lịch sử lịch trình
# ───────────────────────────────────────────────
# [THÊM MỚI] — module mới để lưu lịch sử sinh lịch trình
def save_history(uid, itinerary_text):
    doc = {
        "content": itinerary_text,
        "timestamp": datetime.now(timezone.utc),
    }
    db.collection("itineraries").document(uid).collection("plans").add(doc)

def load_history(uid):
    q = (
        db.collection("itineraries")
        .document(uid)
        .collection("plans")
        .order_by("timestamp", direction=firestore.Query.DESCENDING)
        .limit(5)
    )
    return [d.to_dict() for d in q.stream()]

# ───────────────────────────────────────────────
# MAIN UI — thiết kế giao diện du lịch
# ───────────────────────────────────────────────
# [THAY ĐỔI] — bỏ hộp thoại chat, thay thành form nhập du lịch
st.markdown("<h1 style='text-align: center; color: #0E86D4;'>🌍 AI Travel Planner</h1>", unsafe_allow_html=True)
st.caption("Plan your dream trip effortlessly with AI ✈️")

if "user" not in st.session_state:
    st.session_state.user = None
if "show_signup" not in st.session_state:
    st.session_state.show_signup = False

# ───────────────────────────────────────────────
# LOGIN DISPLAY
# ───────────────────────────────────────────────
if not st.session_state.user:
    if st.session_state.show_signup:
        signup_form()
    else:
        login_form()
    st.stop()

# ───────────────────────────────────────────────
# LOGGED IN INTERFACE — phần chính của app
# ───────────────────────────────────────────────
st.success(f"Hello {st.session_state.user['email']} 👋")

# [THÊM MỚI] — sidebar nhập thông tin chuyến đi
with st.sidebar:
    st.header("🧭 Trip Settings")
    origin = st.text_input("Origin City")
    destination = st.text_input("Destination City")
    col1, col2 = st.columns(2)
    with col1:
        start_date = st.date_input("Start Date")
    with col2:
        end_date = st.date_input("End Date")

    interests = st.multiselect("Interests", ["Food", "Museums", "Nature", "Nightlife"])
    pace = st.radio("Pace", ["Relaxed", "Normal", "Tight"])

    if st.button("Generate Itinerary ✈️"):
        with st.spinner("Generating your AI-powered itinerary..."):
            itinerary = generate_itinerary(origin, destination, start_date, end_date, interests, pace)
            st.session_state.itinerary = itinerary
            save_history(st.session_state.user["uid"], itinerary)
            st.success("Schedule created!")

# 🟩 [THÊM MỚI] — hiển thị lịch trình ở khung chính
if "itinerary" in st.session_state:
    st.divider()
    st.subheader("🗓️ Your AI-Generated Itinerary")
    st.markdown(f"<div style='background:#f8f9fa;padding:15px;border-radius:10px;'>{st.session_state.itinerary}</div>", unsafe_allow_html=True)

# 🟩 [THÊM MỚI] — khối xem lại lịch sử
with st.expander("📜Review recent schedule history"):
    history = load_history(st.session_state.user["uid"])
    if history:
        for item in history:
            t = item.get("timestamp", "")
            c = item.get("content", "")
            st.markdown(f"**{t}**\n\n{c}\n\n---")
    else:
        st.info("Haven't any history!")

# [THÊM MỚI] — nút đăng xuất đơn giản
st.divider()
if st.button("Log out"):
    st.session_state.user = None
    st.session_state.itinerary = None
    st.success("Logged out!")
    st.rerun()

# ───────────────────────────────────────────────
# 🎨 CSS CUSTOM — style nền & nút
# ───────────────────────────────────────────────
st.markdown("""
<style>
/* Toàn bộ nền ứng dụng */
.stApp {
    background-color: #f0f8ff; /* Xanh nhạt: AliceBlue */
    color: black; /* Toàn bộ chữ trong app chuyển sang đen */
}

/* Tiêu đề và heading */
h1, h2, h3, h4, h5, h6, p, label, div, span {
    color: black !important; /* Tất cả heading, text, label, paragraph đều đen */
}

/* Sidebar */
[data-testid="stSidebar"] {
    background-color: #e3f2fd; /* Giữ sidebar tối (tùy ý bạn có thể đổi) */
    color: white !important;   /* Nếu muốn chữ trong sidebar là trắng để dễ nhìn */
}

/* Input fields: nền đen, chữ trắng, viền mềm */
    .stTextInput > div > div > input {
        background-color: #212529 !important;
        color: white !important;
        border-radius: 8px !important;
        border: 1px solid #444 !important;
        padding: 10px !important;
    }

    /* Date input: nền đen, chữ trắng */
    .stDateInput > div > div > input {
        background-color: #212529 !important;
        color: white !important;
        border-radius: 8px !important;
    }

    /* Dropdown Interests: NỀN TRẮNG, CHỮ ĐEN, VIỀN ĐẸP */
    .stSelectbox > div > div {
        background-color: #212529 !important;
        color: white !important;
        border-radius: 8px !important;
    }

    /* Khi mở dropdown: menu hiện sáng, chữ đen */
    div[data-baseweb="select"] > div {
        background-color: white !important;
        border: 1px solid #ccc !important;
        border-radius: 8px !important;
        box-shadow: 0 4px 8px rgba(0,0,0,0.1) !important;
    }

    /* Các option trong dropdown: chữ đen, hover xanh nhạt */
    ul[role="listbox"] li {
        color: #000000 !important;
        padding: 10px 15px !important;
    }
    ul[role="listbox"] li:hover {
        background-color: #e3f2fd !important;
        color: #1976d2 !important;
        font-weight: 500;
    }

    /* Nút mũi tên dropdown */
    [data-baseweb="select"] svg {
        color: white !important;
    }

    /* Placeholder trong input */
    input::placeholder {
        color: #bbbbbb !important;
    }                   

/* 🔘 Nút bấm chính */
.stButton>button {
    background-color: #0E86D4;  /* Màu nền nút xanh */
    color: while !important;    /* Chữ trắng rõ ràng */
    border-radius: 8px;
    border: none;
    font-weight: 500;
}

/* 🔘 Nút khi hover */
.stButton>button:hover {
    background-color: #0b6aa0; /* Xanh dương đậm hơn khi hover */
    color: white !important;
}

/* 📜 Khu vực lịch trình — chữ đen rõ ràng */
.itinerary-box {
    color: black !important;            /* Chữ đen */
    background-color: #f8f9fa;          /* Nền xám sáng */
    padding: 15px;
    border-radius: 10px;
    line-height: 1.6;
    font-size: 16px;
}
</style>
""", unsafe_allow_html=True)
