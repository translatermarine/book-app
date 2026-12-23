import streamlit as st
import requests
import pandas as pd
import altair as alt
from datetime import date, timedelta
import folium
from streamlit_folium import st_folium
import html
import urllib.parse
from datetime import datetime, timezone


AUTH_KEY = st.secrets["AUTH_KEY"]
BASE = "http://data4library.kr/api"

# 화면에 보여줄 순서
AGE_ORDER = ["영유아", "유아", "초등", "청소년", "20대", "30대", "40대", "50대", "60대이상"]
GENDER_ORDER = ["남성", "여성"]

REGION_CODES = {"서울": 11, "부산": 21, "대구": 22, "인천": 23, "광주": 24, "대전": 25,
                "울산": 26, "세종": 29, "경기": 31, "강원": 32, "충북": 33, "충남": 34,
                "전북": 35, "전남": 36, "경북": 37, "경남": 38, "제주": 39}
KDC_MAIN = {"0": "총류", "1": "철학", "2": "종교", "3": "사회과학", "4": "자연과학",
            "5": "기술과학", "6": "예술", "7": "언어", "8": "문학", "9": "역사"}
KDC_MID = {
    "00": "총류", "01": "도서학·서지학", "02": "문헌정보학", "03": "백과사전",
    "04": "강연집·수필집·연설문집", "05": "일반연속간행물", "06": "일반학회·단체·협회·기관",
    "07": "신문·언론·저널리즘", "08": "일반전집·총서", "09": "향토자료",
    "10": "철학", "11": "형이상학", "12": "인식론·인과론·인간학", "13": "철학의 체계",
    "14": "경학", "15": "동양철학·사상", "16": "서양철학", "17": "논리학", "18": "심리학",
    "19": "윤리학·도덕철학",
    "20": "종교", "21": "비교종교", "22": "불교", "23": "기독교", "24": "도교", "25": "천도교",
    "26": "신도", "27": "힌두교·브라만교", "28": "이슬람교", "29": "기타 제종교",
    "30": "사회과학", "31": "통계학", "32": "경제학", "33": "사회학·사회문제", "34": "정치학",
    "35": "행정학", "36": "법학", "37": "교육학", "38": "풍속·예절·민속학", "39": "국방·군사학",
    "40": "자연과학", "41": "수학", "42": "물리학", "43": "화학", "44": "천문학", "45": "지학",
    "46": "광물학", "47": "생명과학", "48": "식물학", "49": "동물학",
    "50": "기술과학", "51": "의학", "52": "농업·농학", "53": "일반·토목·환경공학",
    "54": "건축공학", "55": "기계공학", "56": "전기·전자공학", "57": "화학공학", "58": "제조업",
    "59": "생활과학",
    "60": "예술", "61": "건축물", "62": "조각·조형예술", "63": "공예·장식미술", "64": "서예",
    "65": "회화·도화", "66": "사진예술", "67": "음악", "68": "공연예술·매체예술",
    "69": "오락·스포츠",
    "70": "언어", "71": "한국어", "72": "중국어", "73": "일본어·기타아시아어", "74": "영어",
    "75": "독일어", "76": "프랑스어", "77": "스페인어·포르투갈어", "78": "이탈리아어",
    "79": "기타어",
    "80": "문학", "81": "한국문학", "82": "중국문학", "83": "일본·기타아시아문학",
    "84": "영미문학", "85": "독일문학", "86": "프랑스문학", "87": "스페인·포르투갈문학",
    "88": "이탈리아문학", "89": "기타문학",
    "90": "역사", "91": "아시아", "92": "유럽", "93": "아프리카", "94": "북아메리카",
    "95": "남아메리카", "96": "오세아니아", "97": "양극지방", "98": "지리", "99": "전기",
}

# 책의 분류번호 앞 3자리 (예: 813.6 → 813)
def kdc_code(b):
    c = str(b.get("class_no") or "").strip()
    return c[:3] if c[:3].isdigit() and len(c) >= 3 else ""

# 분류명 마지막 부분 (예: 문학 > 한국문학 > 소설 → 소설)
def last_name(b):
    parts = [p.strip() for p in (b.get("class_nm") or "").split(">") if p.strip()]
    return parts[-1] if parts else "미분류"

# 검색 결과용: 대분류 → 중분류 → 소분류 단계별 필터
def kdc_filter(books, key):
    codes = [kdc_code(b) for b in books]
    names = {kdc_code(b): last_name(b) for b in books}
    cnt = lambda p: sum(c.startswith(p) for c in codes)
    c1, c2, c3 = st.columns(3)

    mains = sorted({c[0] for c in codes if c})
    m = c1.selectbox("대분류", ["전체"] + mains, key=f"{key}_m",
                     format_func=lambda x: x if x == "전체" else f"{x}00 {KDC_MAIN[x]} ({cnt(x)}권)")
    if m == "전체":
        return books

    mids = sorted({c[:2] for c in codes if c.startswith(m)})
    d = c2.selectbox("중분류", ["전체"] + mids, key=f"{key}_d_{m}",
                     format_func=lambda x: x if x == "전체" else f"{x}0 {KDC_MID.get(x, '')} ({cnt(x)}권)")
    if d == "전체":
        return [b for b, c in zip(books, codes) if c.startswith(m)]

    smalls = sorted({c for c in codes if c.startswith(d)})
    s = c3.selectbox("소분류", ["전체"] + smalls, key=f"{key}_s_{d}",
                     format_func=lambda x: x if x == "전체" else f"{x} {names.get(x, '')} ({cnt(x)}권)")
    prefix = d if s == "전체" else s
    return [b for b, c in zip(books, codes) if c.startswith(prefix)]

# 'Y', 'true', '1' 등을 '예'로 판단 (값이 없으면 None)
def is_yes(v):
    if v is None or v == "":
        return None
    return str(v).strip().upper() in ("Y", "TRUE", "1")

# 실제로 정보나루에 요청 (성공한 결과만 1시간 저장)
# 비어 있으면 '임시 저장'만 할 항목들
EMPTY_CHECK = {
    "usageAnalysisList": ["loanHistory", "coLoanBooks", "maniaRecBooks", "readerRecBooks"],
    "hotTrend": ["results"],
    "loanItemSrch": ["docs"],
}

class EmptyResult(Exception):
    pass

DAILY_LIMIT = 20000

class LimitReached(Exception):
    pass

class ApiError(Exception):
    pass

@st.cache_resource
def usage_counter():
    return {"date": "", "count": 0}

def request_api(endpoint, params):
    c = usage_counter()
    today = (datetime.now(timezone.utc) + timedelta(hours=9)).date().isoformat()  # 한국 날짜
    if c["date"] != today:
        c["date"], c["count"] = today, 0
    if c["count"] >= DAILY_LIMIT:
        raise LimitReached()
    c["count"] += 1
    relay = st.secrets.get("RELAY_URL")
    if relay:
        params = dict(params, format="json")
        r = requests.get(f"{relay}/api/{endpoint}", params=params,
                         headers={"X-Relay-Token": st.secrets["RELAY_TOKEN"]},
                         timeout=40)
    else:
        params = dict(params, authKey=AUTH_KEY, format="json")
        r = requests.get(f"{BASE}/{endpoint}", params=params, timeout=30)

    r.raise_for_status()
    data = r.json().get("response", {})
    if "error" in data:
        raise ApiError(data["error"])
    return data




@st.cache_data(ttl=600)      # 모든 응답: 10분 저장
def fetch_short(endpoint, **params):
    return request_api(endpoint, params)

@st.cache_data(ttl=3600)     # 제대로 된 응답만: 1시간 저장
def fetch_long(endpoint, **params):
    res = fetch_short(endpoint, **params)
    if any(not res.get(k) for k in EMPTY_CHECK.get(endpoint, [])):
        raise EmptyResult()   # 비어 있으면 1시간 저장 안 함
    return res


def call_api(endpoint, **params):
    try:
        return fetch_long(endpoint, **params)
    except ApiError as e:
        if "ISBN" not in str(e):   # ISBN 오류는 화면에서 따로 안내하므로 숨김
            st.error(f"정보나루 응답 오류: {e}")
        return {}


    except LimitReached:
        st.error("오늘 준비된 조회 횟수를 다 썼어요. 내일 다시 이용해 주세요.")
        return {}
    except EmptyResult:
        return fetch_short(endpoint, **params)
    except (requests.exceptions.RequestException, ValueError):
        st.warning("정보나루 서버 응답이 늦어요. 잠시 뒤 R을 눌러 다시 시도해 주세요.")
        return {}


# 도서 상세 조회 결과에서 성별/나이대 대출 정보 꺼내기
def get_loan_part(dtl, key, item):
    li = dtl.get("loanInfo", [])
    parts = li if isinstance(li, list) else [li]
    for p in parts:
        if key in p:
            return [x[item] for x in p[key]]
    return []

# 첫 화면에서 책을 누르면: 검색창에 제목을 넣고 그 책으로 바로 이동
def open_book(b):
    title = b["bookname"].split(":")[0].strip()
    st.session_state["kw"] = title
    st.session_state["mode"] = "제목으로 찾기"
    st.session_state["jump"] = b
    st.session_state["jump_kw"] = title

def go_home():
    st.session_state["kw"] = ""
    st.session_state.pop("jump", None)
    st.session_state.pop("jump_kw", None)

def move_page(step):
    st.session_state["page"] += step
    st.session_state.pop("jump", None)
def pick_book(isbn):
    st.session_state["pick"] = isbn


# 누르면 그 책으로 이동하는 버튼 (함께 빌린 책, 추천도서에서 같이 사용)
def jump_button(b, keyword, key, label=None):
    if st.button(label or b["bookname"], key=key):
        st.session_state["jump"] = b
        st.session_state["jump_kw"] = keyword
        st.rerun()

# '20대(남)', '남', '남성' 등 어떤 표기든 '남성'/'여성'으로 통일
def norm_gender(x):
    x = str(x).strip()
    if "(" in x:
        x = x.split("(")[-1]
    if x.startswith("남"):
        return "남성"
    if x.startswith("여"):
        return "여성"
    return x


# 정해둔 순서대로 정렬 (목록에 없는 이름은 맨 뒤로)
def rank(v, order):
    v = str(v).replace(" ", "")
    for i, o in enumerate(order):
        if v.startswith(o):
            return i
    return 99

def sort_labels(values, order):
    return sorted(dict.fromkeys(values), key=lambda v: rank(v, order))

# 빈 값 제거 → 같은 이름끼리 합산 → 비율 계산
def to_df(df):
    df = df.copy()
    df = df[df["label"].astype(str).str.strip() != ""]
    df["loanCnt"] = pd.to_numeric(df["loanCnt"], errors="coerce").fillna(0)
    df = df.groupby("label", as_index=False)["loanCnt"].sum()
    total = df["loanCnt"].sum()
    df["pct"] = (df["loanCnt"] / total * 100).round(1) if total else 0
    return df

# 막대그래프 + '퍼센트 (건수)' 표시 (vertical=True면 세로 막대)
def show(df, order, vertical=False):
    df = df.copy()
    df["표시"] = df.apply(lambda r: f"{r['pct']}% ({int(r['loanCnt']):,}건)", axis=1)
    labels = sort_labels(df["label"], order)
    top = max(df["pct"].max() * 1.3, 10)

    if vertical:
        base = alt.Chart(df).encode(
            x=alt.X("label:N", sort=labels, title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("pct:Q", title="비율(%)", scale=alt.Scale(domain=[0, top])),
        )
        chart = base.mark_bar() + base.mark_text(dy=-10, color="white").encode(text="표시:N")
    else:
        base = alt.Chart(df).encode(
            y=alt.Y("label:N", sort=labels, title=None),
            x=alt.X("pct:Q", title="비율(%)", scale=alt.Scale(domain=[0, top * 1.1])),
        )
        chart = base.mark_bar() + base.mark_text(align="left", dx=4, color="white").encode(text="표시:N")

    st.altair_chart(chart)


st.title("책 한눈에 보기")
st.caption("데이터 출처: 도서관 정보나루")

# 왼쪽 사이드바: 내 위치 설정
with st.sidebar:
    st.header("내 위치")
    my_region = st.selectbox("시·도", list(REGION_CODES.keys()),
                             index=list(REGION_CODES.keys()).index("세종"), key="my_region")
    my_city = st.text_input("시·군·구 (선택)", placeholder="예: 청주, 수원, 강남구", key="my_city")
    st.caption("책 화면의 '근처 도서관' 탭에서 이 지역의 소장 도서관을 보여줘요.")

# 피드백 버튼 (화면 왼쪽 아래 고정)
def send_feedback(score, text):
    url = st.secrets.get("FORM_URL")
    if not url:
        st.toast("피드백 설정이 아직 안 되어 있어요.")
        return
    try:
        r = requests.post(url, data={st.secrets["ENTRY_SCORE"]: str(int(score * 2)),
                                     st.secrets["ENTRY_TEXT"]: text}, timeout=10)
        r.raise_for_status()
        st.toast("소중한 의견 고마워요!", icon="✅")
    except requests.exceptions.RequestException:
        st.toast("전송에 실패했어요. 잠시 뒤 다시 시도해 주세요.", icon="⚠️")

st.markdown("""
<style>
.st-key-feedback_box {position: fixed; bottom: 20px; left: 20px; z-index: 1000000; width: auto;}
</style>
""", unsafe_allow_html=True)

with st.container(key="feedback_box"):
    with st.popover("💬 피드백"):
        with st.form("feedback_form", clear_on_submit=True):
            st.caption("개인정보는 수집하지 않으며, 보내 주신 의견은 앱 개선에만 사용됩니다.")
            score = st.select_slider("별점", options=[i / 2 for i in range(1, 11)],
                                     value=5.0, format_func=lambda x: f"★ {x:.1f}")
            text = st.text_area("보완할 점", placeholder="이용하면서 불편했던 점이나 추가했으면 하는 기능이 있다면 자유롭게 적어 주세요.")
            if st.form_submit_button("보내기"):
                send_feedback(score, text)

if "q" in st.query_params:
    st.session_state["kw"] = st.query_params["q"]
    st.session_state["mode"] = "제목으로 찾기"
    st.session_state.pop("jump", None)
    del st.query_params["q"]

st.button("홈으로", on_click=go_home)

mode = st.radio("검색 방식", ["제목으로 찾기", "저자로 찾기", "키워드로 넓게 찾기"], horizontal=True, key="mode")
# 검색용 분류 필터 ('필터 적용'을 눌러야 검색 결과에 반영)
st.markdown("**분류 필터 (KDC)**")
f1, f2, f3 = st.columns(3)
s_main = f1.selectbox("대분류", ["전체"] + list(KDC_MAIN), key="s_main",
                      format_func=lambda x: x if x == "전체" else f"{x}00 {KDC_MAIN[x]}")
s_mid_opts = ["전체"] + [k for k in KDC_MID if s_main != "전체" and k.startswith(s_main)]
s_mid = f2.selectbox("중분류", s_mid_opts, key=f"s_mid_{s_main}", disabled=s_main == "전체",
                     format_func=lambda x: x if x == "전체" else f"{x}0 {KDC_MID[x]}")
small_slot = f3.empty()
small_slot.selectbox("소분류", ["전체"], key="s_small_off", disabled=True)

NO_FILTER = ("전체", "전체", "전체")
applied = st.session_state.get("applied", NO_FILTER)
b1, b2, b3 = st.columns([1, 1, 3])
if b1.button("필터 적용", type="primary", key="apply_filter"):
    s_small = st.session_state.get(f"s_small_{s_mid}", "전체") if s_mid != "전체" else "전체"
    applied = (s_main, s_mid, s_small)
    st.session_state["applied"] = applied
    st.session_state.pop("jump", None)
if b2.button("필터 해제", key="clear_filter", disabled=applied == NO_FILTER):
    applied = NO_FILTER
    st.session_state["applied"] = applied
    st.session_state.pop("jump", None)
if applied != NO_FILTER:
    a_main, a_mid, a_small = applied
    label = KDC_MAIN[a_main]
    if a_mid != "전체":
        label += f" > {KDC_MID[a_mid]}"
    if a_small != "전체":
        label += f" > {a_small}"
    b3.caption(f"적용 중: {label}")

keyword = st.text_input("검색어를 입력하세요", placeholder="예: 데미안", key="kw")

# 검색어가 없을 때 첫 화면: 대출 급상승 도서
if not keyword:
        # 분류 필터를 적용했으면: 그 분류의 인기 도서부터 보여 주기
    if applied != NO_FILTER:
        a_main, a_mid, a_small = applied
        end = date.today() - timedelta(days=1)
        fp = {"startDt": (end - timedelta(days=365)).isoformat(),
              "endDt": end.isoformat(), "pageSize": 100}
        if a_mid != "전체":
            fp["dtl_kdc"] = a_mid
        else:
            fp["kdc"] = a_main
        fres = call_api("loanItemSrch", **fp)
        fbooks = [d.get("doc", d) for d in fres.get("docs", [])]

        # 소분류 칸 채우기 (적용한 중분류와 지금 고른 중분류가 같을 때)
        if s_mid != "전체" and s_mid == a_mid:
            fnames = {kdc_code(b): last_name(b) for b in fbooks}
            fopts = ["전체"] + sorted({kdc_code(b) for b in fbooks if kdc_code(b).startswith(s_mid)})
            small_slot.selectbox("소분류", fopts, key=f"s_small_{s_mid}",
                                 format_func=lambda x: x if x == "전체" else f"{x} {fnames.get(x, '')}")
        if a_small != "전체":
            fbooks = [b for b in fbooks if kdc_code(b) == a_small]

        st.subheader(f"{label} 인기 도서")
        if not fbooks:
            st.info("이 분류의 인기 도서 정보를 불러오지 못했어요. 다른 분류를 골라 보세요.")
        else:
            st.caption("최근 1년 · 전체 연령 · 대출 많은 순 · 누르면 바로 볼 수 있어요 · "
                       "검색어를 입력하면 이 분류 안에서 찾아요")
            for i, b in enumerate(fbooks[:20]):
                st.button(f"{i + 1}위  {b['bookname']}  · 대출 {int(b.get('loan_count') or 0):,}회",
                          key=f"f_{a_mid}_{a_small}_{i}", on_click=open_book, args=(b,))
            if len(fbooks) > 20:
                with st.expander(f"21~{len(fbooks)}위 더보기"):
                    for i, b in enumerate(fbooks[20:], start=20):
                        st.button(f"{i + 1}위  {b['bookname']}  · 대출 {int(b.get('loan_count') or 0):,}회",
                                  key=f"f_{a_mid}_{a_small}_{i}", on_click=open_book, args=(b,))
        st.divider()

    hist = st.session_state.get("history", [])
    if hist:
        st.subheader("내가 본 책 기반 추천")
        recent = hist[-3:]
        st.caption("최근 본 책: " + ", ".join(h["bookname"].split(":")[0].strip() for h in recent))
        seen_isbn = {h["isbn13"] for h in hist}
        score, pool = {}, {}
        for h in recent:
            data = call_api("usageAnalysisList", isbn13=h["isbn13"])
            for key in ["coLoanBooks", "maniaRecBooks", "readerRecBooks"]:
                for x in data.get(key, []):
                    b = x.get("book", x)
                    isbn = b.get("isbn13")
                    if not isbn or isbn in seen_isbn:
                        continue
                    score[isbn] = score.get(isbn, 0) + 1
                    pool[isbn] = b
        recs = sorted(score, key=lambda i: score[i], reverse=True)[:10]
        if not recs:
            st.info("추천할 책을 찾지 못했어요. 책을 몇 권 더 둘러보세요.")
        else:
            st.caption("여러 책에서 겹쳐 추천될수록 위에 나와요 · (×숫자)는 겹친 횟수")
            for i, isbn in enumerate(recs):
                b = pool[isbn]
                st.button(f"{b['bookname']}  (×{score[isbn]})", key=f"rec_{i}_{isbn}",
                          on_click=open_book, args=(b,))
        st.button("기록 지우기", on_click=lambda: st.session_state.pop("history", None))
        st.divider()

    st.subheader("요즘 뜨는 책")
    st.caption("최근 3일간 대출 순위가 급상승한 책 · 옆으로 밀어서 더 보기 · 누르면 바로 볼 수 있어요")
    search_dt = (date.today() - timedelta(days=1)).isoformat()
    hot = call_api("hotTrend", searchDt=search_dt)

    seen, hot_books = set(), []
    for d in hot.get("results", []):
        day = d.get("result", d)
        for x in day.get("docs", []):
            b = x.get("doc", x)
            if b.get("isbn13") not in seen:
                seen.add(b.get("isbn13"))
                hot_books.append(b)
    hot_books.sort(key=lambda b: int(b.get("difference") or 0), reverse=True)

    if not hot_books:
        st.info("요즘 뜨는 책 정보를 불러오지 못했어요.")
    else:
        cards = ""
        for b in hot_books:
            title = b["bookname"].split(":")[0].strip()
            q = urllib.parse.quote(title)
            img = html.escape(b.get("bookImageURL", ""))
            cards += (
                f'<a href="?q={q}" target="_self" style="flex:0 0 130px;text-decoration:none;color:inherit;">'
                f'<img src="{img}" style="width:120px;height:170px;object-fit:cover;border-radius:8px;">'
                f'<div style="width:120px;margin-top:6px;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{html.escape(title)}</div>'
                f'<div style="font-size:12px;color:#aaa;">▲ {b.get("difference", "")}계단 상승</div></a>'
            )
        st.markdown(
            f'<div style="display:flex;gap:16px;overflow-x:auto;padding-bottom:12px;">{cards}</div>',
            unsafe_allow_html=True,
        )



# 첫 화면 2: 나이대별 인기 도서
AGE_CODES = {"영유아": 0, "유아": 6, "초등": 8, "청소년": 14, "20대": 20,
             "30대": 30, "40대": 40, "50대": 50, "60대이상": 60}
KDC_NAMES = {"0": "총류", "1": "철학", "2": "종교", "3": "사회과학", "4": "자연과학",
             "5": "기술과학", "6": "예술", "7": "언어", "8": "문학", "9": "역사"}

if not keyword:
    st.divider()
    st.subheader("인기 도서")
    AGE_CODES = {"전체": None, "영유아": 0, "유아": 6, "초등": 8, "청소년": 14,
                "20대": 20, "30대": 30, "40대": 40, "50대": 50, "60대이상": 60}
    
    age_sel = st.radio("나이대", list(AGE_CODES), horizontal=True, key="pop_age")
    box = st.expander("분류 필터 (KDC)", expanded=True)
    c1, c2, c3 = box.columns(3)
    main = c1.selectbox("대분류", ["전체"] + list(KDC_MAIN), key="pop_main",
                        format_func=lambda x: x if x == "전체" else f"{x}00 {KDC_MAIN[x]}")
    mid_opts = ["전체"] + [k for k in KDC_MID if main != "전체" and k.startswith(main)]
    mid = c2.selectbox("중분류", mid_opts, key=f"pop_mid_{main}", disabled=main == "전체",
                       format_func=lambda x: x if x == "전체" else f"{x}0 {KDC_MID[x]}")

    end = date.today() - timedelta(days=1)
    params = {"startDt": (end - timedelta(days=365)).isoformat(),
              "endDt": end.isoformat(), "pageSize": 100}
    if AGE_CODES[age_sel] is not None:
        params["age"] = AGE_CODES[age_sel]
    if mid != "전체":
        params["dtl_kdc"] = mid
    elif main != "전체":
        params["kdc"] = main

    res = call_api("loanItemSrch", **params)
    pop = [d.get("doc", d) for d in res.get("docs", [])]

    # 소분류: 정보나루가 지원하지 않아서 받아 온 100권 안에서 거름
    names = {kdc_code(b): last_name(b) for b in pop}
    small_opts = ["전체"]
    if mid != "전체":
        small_opts += sorted({kdc_code(b) for b in pop if kdc_code(b).startswith(mid)})
    small = c3.selectbox("소분류", small_opts, key=f"pop_small_{mid}", disabled=mid == "전체",
                         format_func=lambda x: x if x == "전체" else f"{x} {names.get(x, '')}")
    if small != "전체":
        pop = [b for b in pop if kdc_code(b) == small]
    if mid != "전체":
        box.caption("소분류는 인기 상위 100권에 실제로 있는 분류만 보여요.")

    if small != "전체":
        kdc_sel = f"{KDC_MID[mid]} > {names[small]}"
    elif mid != "전체":
        kdc_sel = KDC_MID[mid]
    elif main != "전체":
        kdc_sel = KDC_MAIN[main]
    else:
        kdc_sel = "전체"



    if not pop:
        st.info("인기 도서 정보를 불러오지 못했어요.")
    else:
        st.caption(f"최근 1년 · {age_sel} · {kdc_sel} 분야 대출 순위")
        for i, b in enumerate(pop[:10]):
            st.button(f"{b.get('ranking', i + 1)}위  {b['bookname']}",
                    key=f"pop_{age_sel}_{kdc_sel}_{i}", on_click=open_book, args=(b,))
        if len(pop) > 10:
            with st.expander(f"11~{len(pop)}위 더보기"):
                for i, b in enumerate(pop[10:], start=10):
                    st.button(f"{b.get('ranking', i + 1)}위  {b['bookname']}",
                            key=f"pop_{age_sel}_{kdc_sel}_{i}", on_click=open_book, args=(b,))

        if kdc_sel == "전체":
            subj = pd.Series([(b.get("class_nm") or "미분류").split(">")[0].strip()
                            for b in pop]).value_counts().reset_index()
            subj.columns = ["분야", "권수"]
            subj["비율"] = (subj["권수"] / subj["권수"].sum() * 100).round(1)
            st.markdown(f"**{age_sel} 인기 도서 {len(pop)}권의 분야 비율**")
            st.altair_chart(
                alt.Chart(subj).mark_bar().encode(
                    x=alt.X("비율:Q", title="비율(%)"),
                    y=alt.Y("분야:N", sort="-x", title=None),
                    tooltip=["분야", "권수", "비율"],
                ),
                use_container_width=True,
            )


if keyword:
        # 적용된 필터 ('필터 적용'을 눌렀을 때만 바뀜)
    a_main, a_mid, a_small = applied
    filt = a_mid if a_mid != "전체" else (a_main if a_main != "전체" else "")
    filter_on = bool(filt)

    # 검색어·방식·적용된 필터가 바뀌면 1쪽부터
    if st.session_state.get("page_key") != (mode, keyword, applied):
        st.session_state["page_key"] = (mode, keyword, applied)
        st.session_state["page"] = 1
        st.session_state.pop("pick", None)
    page = st.session_state["page"]

    size = 50 if filter_on else 20   # 분류로 거를 땐 더 많이 받아 오기
    p = dict(pageSize=size, pageNo=page, sort="loan", order="desc")
    if mode == "제목으로 찾기":
        r1 = call_api("srchBooks", title=keyword, **p)
        r2 = call_api("srchBooks", keyword=keyword, **p)
        has_next = len(r1.get("docs", [])) == size or len(r2.get("docs", [])) == size
        kw = keyword.replace(" ", "")
        merged = {}
        for d in r1.get("docs", []) + r2.get("docs", []):
            b = d.get("doc", d)
            if kw in b.get("bookname", "").replace(" ", ""):
                merged[b.get("isbn13") or b.get("bookname")] = b
        books = list(merged.values())
    else:
        if mode == "저자로 찾기":
            res = call_api("srchBooks", author=keyword, **p)
        else:
            res = call_api("srchBooks", keyword=keyword, **p)
        books = [d.get("doc", d) for d in res.get("docs", [])]
        has_next = len(books) == size

    books.sort(key=lambda b: (b["bookname"].split(":")[0].strip() != keyword.strip(),
                              -int(b.get("loan_count") or 0)))
    found = len(books)

    # 소분류 칸 채우기 (지금 고른 중분류 기준, 이번 쪽 결과에 있는 분류만)
    names = {kdc_code(b): last_name(b) for b in books}
    small_opts = ["전체"]
    if s_mid != "전체":
        small_opts += sorted({kdc_code(b) for b in books if kdc_code(b).startswith(s_mid)})
    small_slot.selectbox("소분류", small_opts, key=f"s_small_{s_mid}", disabled=s_mid == "전체",
                         format_func=lambda x: x if x == "전체" else f"{x} {names.get(x, '')}")

    # 적용된 분류로 거르기
    if filt:
        books = [b for b in books if kdc_code(b).startswith(filt)]
    if a_small != "전체":
        books = [b for b in books if kdc_code(b) == a_small]

    # 출판사·연도 필터 (이번 쪽 결과 안에서)
    if books:
        with st.expander("출판사·연도 필터"):
            pubs = sorted({b.get("publisher", "") for b in books if b.get("publisher")})
            sel_pubs = st.multiselect("출판사", pubs, placeholder="전체")
            years = sorted({int(b["publication_year"]) for b in books
                            if str(b.get("publication_year", "")).isdigit()})
            yr = None
            if len(years) >= 2:
                yr = st.slider("출판연도", years[0], years[-1], (years[0], years[-1]))
        if sel_pubs:
            books = [b for b in books if b.get("publisher") in sel_pubs]
        if yr:
            books = [b for b in books if str(b.get("publication_year", "")).isdigit()
                     and yr[0] <= int(b["publication_year"]) <= yr[1]]

    # 이전 / 다음
    if page > 1 or has_next:
        c1, c2, c3 = st.columns([1, 2, 1])
        c1.button("◀ 이전", on_click=move_page, args=(-1,), disabled=page == 1, key="prev_page")
        c2.markdown(f"<div style='text-align:center;padding-top:8px'>{page}쪽</div>",
                    unsafe_allow_html=True)
        c3.button("다음 ▶", on_click=move_page, args=(1,), disabled=not has_next, key="next_page")

    if found and not books and not st.session_state.get("jump"):
        st.warning("이 쪽에는 적용한 분류·조건에 맞는 책이 없어요. '다음 ▶'으로 뒤쪽 결과를 보거나 필터를 바꿔 보세요.")
        st.stop()



    if not books and not st.session_state.get("jump"):

        st.warning("검색 결과가 없어요. 다른 검색어로 해보세요.")
        st.stop()

    # 함께 빌린 책에서 이동해 온 경우엔 그 책을 보여줌
    jump = st.session_state.get("jump")
    if jump and st.session_state.get("jump_kw") == keyword:
        book = jump
        if st.button("← 검색 결과로 돌아가기"):
            st.session_state.pop("jump")
            st.rerun()
    elif filter_on:
        # 필터 적용 시: 대출 많은 순, 1위 책을 바로 보여 주고 나머지는 목록으로
        books.sort(key=lambda b: -int(b.get("loan_count") or 0))
        pick = st.session_state.get("pick")
        book = next((b for b in books if pick and b.get("isbn13") == pick), books[0])
        st.markdown(f"**필터 결과 {len(books)}권** · 대출 많은 순 · 누르면 그 책을 볼 수 있어요")
        with st.container(height=260, border=True):
            for i, b in enumerate(books):
                now = "▶ " if b is book else ""
                st.button(f"{now}{i + 1}. {b['bookname']} / {b.get('publisher', '')} "
                          f"({b.get('publication_year', '')}) · 대출 {int(b.get('loan_count') or 0):,}회",
                          key=f"pick_{page}_{i}", on_click=pick_book, args=(b.get("isbn13"),))
    else:
        options = {f"{b['bookname']} / {b.get('publisher', '')} ({b.get('publication_year', '')}) · 대출 {int(b.get('loan_count') or 0):,}회": b for b in books}
        choice = st.selectbox("자세히 볼 책을 고르세요", list(options.keys()))
        book = options[choice]


    # ISBN이 비었거나 이상한 판본은 분석 대신 안내
    isbn = str(book.get("isbn13") or "").strip()
    if not (isbn.isdigit() and len(isbn) == 13):
        st.subheader(book["bookname"])
        st.write(f"{book.get('publisher', '')} ({book.get('publication_year', '')})")
        st.info(f"이 판본은 정보나루에 ISBN이 올바르게 등록되어 있지 않아요 (현재 값: {isbn or '없음'}). "
                "자세한 분석을 볼 수 없으니 목록에서 다른 판본을 골라 보세요.")
        st.stop()

    info = call_api("usageAnalysisList", isbn13=book["isbn13"])
    hist = st.session_state.setdefault("history", [])
    if book["isbn13"] not in [h["isbn13"] for h in hist]:
        hist.append({"isbn13": book["isbn13"], "bookname": book["bookname"]})
        st.session_state["history"] = hist[-10:]

    dtl = call_api("srchDtlList", isbn13=book["isbn13"], loaninfoYN="Y")
    if not info and not dtl:
        st.info("정보나루에서 이 판본의 정보를 찾지 못했어요. 목록에서 다른 판본을 골라 보세요.")
        st.stop()

    # 이동해 온 책은 표지 등이 빠져 있으므로 이용 분석 데이터로 채우기
    extra = info.get("book", {})
    if isinstance(extra, dict):
        book = {**extra, **{k: v for k, v in book.items() if v}}

    col1, col2 = st.columns([1, 3])
    with col1:
        if book.get("bookImageURL"):
            st.image(book["bookImageURL"], width=140)
    with col2:
        st.subheader(book["bookname"])
        st.write(book.get("authors", ""))
        cls = book.get("class_nm") or info.get("book", {}).get("class_nm", "") if isinstance(info.get("book"), dict) else book.get("class_nm", "")
        if cls:
            st.caption(f"KDC 분류: {cls} ({book.get('class_no', '')})")

        st.write(f"{book.get('publisher', '')} ({book.get('publication_year', '')})")

    grps = pd.DataFrame([g["loanGrp"] for g in info.get("loanGrps", [])])
    desc = ""
    if isinstance(info.get("book"), dict):
        desc = info["book"].get("description", "")
    desc = html.unescape(desc or book.get("description", "") or "").strip()
    st.markdown("#### 책 소개")
    if not desc:
        st.caption("책 소개 정보가 없어요.")
    elif len(desc) > 200:
        st.write(desc[:200] + "…")
        with st.expander("전체 소개 보기"):
            st.write(desc)
    else:
        st.write(desc)

    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(["누가 많이 빌렸나", "핵심 키워드", "함께 빌린 책", "대출 추이", "추천도서 비교", "근처 도서관"])




    with tab1:
        view = st.radio("보기 방식", ["성별", "나이대", "나이대별 성별"], horizontal=True)
        limit_note = "조건별 상위 데이터만 집계되어, 표시된 그룹 중 비율입니다."

        if view == "성별":
            items = get_loan_part(dtl, "genderResult", "gender")
            if items:
                df = pd.DataFrame(items).rename(columns={"name": "label"})
                note = "최근 90일 기준"
            elif not grps.empty:
                df = grps.rename(columns={"gender": "label"})
                note = "최근 30일 기준 (상위 이용자 그룹 합산)"
            else:
                df = pd.DataFrame()

            if df.empty:
                st.info("대출 기록이 적어서 정보가 없어요.")
            else:
                df["label"] = df["label"].map(norm_gender)
                show(to_df(df), GENDER_ORDER, vertical=True)
                st.caption(f"{note} · {limit_note}")

        elif view == "나이대":
            items = get_loan_part(dtl, "ageResult", "age")
            if items:
                df = pd.DataFrame(items).rename(columns={"name": "label"})
                note = "최근 90일 기준"
            elif not grps.empty:
                df = grps.rename(columns={"age": "label"})
                note = "최근 30일 기준 (상위 이용자 그룹 합산)"
            else:
                df = pd.DataFrame()

            if df.empty:
                st.info("대출 기록이 적어서 정보가 없어요.")
            else:
                show(to_df(df), AGE_ORDER)
                st.caption(f"{note} · {limit_note}")

        else:
            if grps.empty:
                st.info("대출 기록이 적어서 정보가 없어요.")
            else:
                g = grps[grps["age"].astype(str).str.strip() != ""].copy()
                ages = sort_labels(g["age"], AGE_ORDER)
                age = st.radio("나이대를 고르세요", ages, horizontal=True)
                sub = g[g["age"] == age].rename(columns={"gender": "label"})
                sub["label"] = sub["label"].map(norm_gender)
                show(to_df(sub), GENDER_ORDER)
                st.caption("최근 30일 기준 · 이 책을 많이 빌린 상위 이용자 그룹만 제공되어 일부 성별이 빠질 수 있어요.")

    with tab2:
        kws = [k["keyword"] for k in info.get("keywords", [])]
        if kws:
            st.write(", ".join(k["word"] for k in kws[:15]))
        else:
            st.info("키워드 정보가 없어요.")

    with tab3:
        co = [c["book"] for c in info.get("coLoanBooks", [])]
        if co:
            st.caption("책 이름을 누르면 그 책의 정보로 이동해요")
            for i, c in enumerate(co):
                if st.button(f"{c['bookname']} / {c['authors']}", key=f"co_{i}"):
                    st.session_state["jump"] = c
                    st.session_state["jump_kw"] = keyword
                    st.rerun()
        else:
            st.info("함께 빌린 책 정보가 없어요.")


    with tab4:
        hist = [h["loan"] for h in info.get("loanHistory", [])]
        if hist:
            df = pd.DataFrame(hist)
            df["loanCnt"] = pd.to_numeric(df["loanCnt"], errors="coerce").fillna(0)
            df = df.sort_values("month")
            chart = alt.Chart(df).mark_line(point=True).encode(
                x=alt.X("month:N", title=None, axis=alt.Axis(labelAngle=-45)),
                y=alt.Y("loanCnt:Q", title="대출 건수"),
                tooltip=[alt.Tooltip("month:N", title="월"),
                         alt.Tooltip("loanCnt:Q", title="대출 건수", format=",")],
            )
            st.altair_chart(chart)
            st.caption("최근 12개월 · 월별 대출 건수")
        else:
            st.info("API에서 이 책의 대출 추이를 받지 못했어요.")
            top = books[0] if books else None
            if top and top["isbn13"] != book["isbn13"]:
                st.caption(f"💡 가장 많이 빌린 판본은 '{top['bookname']}' ({top.get('publisher', '')}, {top.get('publication_year', '')})예요. 그 판본에는 정보가 더 있을 수 있어요.")

            url = book.get("bookDtlUrl")
            if not url:
                res = call_api("srchBooks", isbn13=book["isbn13"], pageSize=1)
                docs = res.get("docs", [])
                if docs:
                    url = docs[0].get("doc", {}).get("bookDtlUrl")
            if url:
                st.link_button("정보나루에서 대출 추이 보기", url)


    with tab5:
        mania = [b["book"] for b in info.get("maniaRecBooks", [])]
        reader = [b["book"] for b in info.get("readerRecBooks", [])]
        if not mania and not reader:
            st.info("추천도서 정보가 없어요.")
        else:
            both = {b.get("isbn13") for b in mania} & {b.get("isbn13") for b in reader}
            st.caption("책 이름을 누르면 그 책의 정보로 이동해요")
            c1, c2 = st.columns(2)
            with c1:
                st.markdown("**마니아를 위한 추천**")
                st.caption("이 책과 함께 읽을 확률이 높은 책")
                for i, b in enumerate(mania):
                    mark = " ★" if b.get("isbn13") in both else ""
                    jump_button(b, keyword, f"m_{i}", b["bookname"] + mark)
            with c2:
                st.markdown("**다독자를 위한 추천**")
                st.caption("이 책과 두루 함께 읽힌 책")
                for i, b in enumerate(reader):
                    mark = " ★" if b.get("isbn13") in both else ""
                    jump_button(b, keyword, f"r_{i}", b["bookname"] + mark)
            st.caption(f"★ 두 목록에 모두 나온 책: {len(both)}권 · 최근 36개월 대출 기준")

    with tab6:
        res = call_api("libSrchByBook", isbn=book["isbn13"],
                       region=REGION_CODES[my_region], pageSize=100)
        libs = [l["lib"] for l in res.get("libs", [])]

        # 시·군·구를 적었으면 주소에 그 이름이 들어간 도서관만 남기기
        city = my_city.strip()
        if city:
            libs = [l for l in libs if city in l.get("address", "")]
        place = f"{my_region} {city}".strip()

        if not libs:
            st.info(f"{place}에서 이 책을 가진 도서관을 찾지 못했어요. 사이드바에서 지역을 바꿔 보세요.")
        else:
            st.markdown(f"**{place}**에서 이 책을 가진 도서관: **{len(libs)}곳**")

            # 지도
            mdf = pd.DataFrame(libs).rename(columns={"latitude": "lat", "longitude": "lon"})
            mdf["lat"] = pd.to_numeric(mdf["lat"], errors="coerce")
            mdf["lon"] = pd.to_numeric(mdf["lon"], errors="coerce")
            mdf = mdf.dropna(subset=["lat", "lon"])
            if not mdf.empty and st.toggle("지도 보기", key=f"map_{book['isbn13']}"):
                m = folium.Map(
                    location=[mdf["lat"].mean(), mdf["lon"].mean()],
                    zoom_start=12,
                    tiles="OpenStreetMap",
                )
                for _, row in mdf.iterrows():
                    folium.CircleMarker(
                        location=[row["lat"], row["lon"]],
                        radius=8,
                        color="#d33",
                        fill=True,
                        fill_color="#d33",
                        fill_opacity=0.8,
                        tooltip=row.get("libName", ""),
                    ).add_to(m)
                if len(mdf) > 1:
                    m.fit_bounds([[mdf["lat"].min(), mdf["lon"].min()],
                                [mdf["lat"].max(), mdf["lon"].max()]])
                st_folium(m, height=400, use_container_width=True, returned_objects=[], key=f"folium_{book['isbn13']}")




            check = st.toggle("대출 가능 여부도 확인하기 (도서관 수만큼 조회해서 조금 느려요)")

            for l in libs[:20]:
                status = ""
                if check:
                    r = call_api("bookExist", libCode=l["libCode"], isbn13=book["isbn13"])
                    ok = is_yes(r.get("result", {}).get("loanAvailable"))
                    status = {True: " · 대출 가능", False: " · 대출 중", None: " · 확인 불가"}[ok]
                with st.container(border=True):
                    st.markdown(f"**{l.get('libName', '')}**{status}")
                    st.caption(f"{l.get('address', '')} · {l.get('tel', '')}")
                    if l.get("operatingTime"):
                        st.caption(f"운영: {l['operatingTime'].replace('~', '∼')} · 휴관: {l.get('closed', '')}")

                    if l.get("homepage"):
                        st.markdown(f"[도서관 홈페이지]({l['homepage']})")

            if len(libs) > 20:
                st.caption(f"20곳까지만 표시했어요. 사이드바에 시·군·구를 적으면 범위를 좁힐 수 있어요.")
            if check:
                st.caption("대출 가능 여부는 어제 기준이에요. 방문 전에 도서관 홈페이지에서 한 번 더 확인하세요.")


    with st.expander("개발자용: 원본 데이터 보기"):
        st.write("이용 분석 (usageAnalysisList)")
        st.json(info)
        st.write("도서 상세 (srchDtlList)")
        st.json(dtl)
