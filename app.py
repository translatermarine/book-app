import streamlit as st
import requests
import pandas as pd
import altair as alt
from datetime import date, timedelta
import folium
from streamlit_folium import st_folium
import html


AUTH_KEY = st.secrets["AUTH_KEY"]
BASE = "http://data4library.kr/api"

# 화면에 보여줄 순서
AGE_ORDER = ["영유아", "유아", "초등", "청소년", "20대", "30대", "40대", "50대", "60대이상"]
GENDER_ORDER = ["남성", "여성"]

REGION_CODES = {"서울": 11, "부산": 21, "대구": 22, "인천": 23, "광주": 24, "대전": 25,
                "울산": 26, "세종": 29, "경기": 31, "강원": 32, "충북": 33, "충남": 34,
                "전북": 35, "전남": 36, "경북": 37, "경남": 38, "제주": 39}

# 'Y', 'true', '1' 등을 '예'로 판단 (값이 없으면 None)
def is_yes(v):
    if v is None or v == "":
        return None
    return str(v).strip().upper() in ("Y", "TRUE", "1")

# 실제로 정보나루에 요청 (성공한 결과만 1시간 저장)
@st.cache_data(ttl=3600)
def fetch(endpoint, **params):
    params.update({"authKey": AUTH_KEY, "format": "json"})
    r = requests.get(f"{BASE}/{endpoint}", params=params, timeout=30)
    r.raise_for_status()
    return r.json().get("response", {})

# 요청이 실패해도 앱이 멈추지 않게 감싸기
def call_api(endpoint, **params):
    try:
        return fetch(endpoint, **params)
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

mode = st.radio("검색 방식", ["제목으로 찾기", "키워드로 넓게 찾기"], horizontal=True, key="mode")
keyword = st.text_input("검색어를 입력하세요", placeholder="예: 데미안", key="kw")

# 검색어가 없을 때 첫 화면: 대출 급상승 도서
if not keyword:
    st.subheader("요즘 뜨는 책")
    st.caption("최근 7일간 대출 순위가 급상승한 책 · 누르면 바로 볼 수 있어요")
    day = (date.today() - timedelta(days=1)).isoformat()
    res = call_api("hotTrend", searchDt=day)
    results = res.get("results", [])
    if not results:
        st.info("급상승 도서 정보를 불러오지 못했어요.")
    for r in results:
        r = r.get("result", r)
        docs = [d["doc"] for d in r.get("docs", [])]
        if not docs:
            continue
        st.markdown(f"**{r.get('date', '')}**")
        cols = st.columns(5)
        for i, b in enumerate(docs[:5]):
            with cols[i]:
                if b.get("bookImageURL"):
                    st.image(b["bookImageURL"], width=110)
                st.button(b["bookname"].split(":")[0].strip(),
                          key=f"hot_{r.get('date', '')}_{i}",
                          on_click=open_book, args=(b,))
                if b.get("difference"):
                    st.caption(f"▲ {b['difference']}계단 상승")

# 첫 화면 2: 나이대별 인기 도서
AGE_CODES = {"영유아": 0, "유아": 6, "초등": 8, "청소년": 14, "20대": 20,
             "30대": 30, "40대": 40, "50대": 50, "60대이상": 60}
KDC_NAMES = {"0": "총류", "1": "철학", "2": "종교", "3": "사회과학", "4": "자연과학",
             "5": "기술과학", "6": "예술", "7": "언어", "8": "문학", "9": "역사"}

if not keyword:
    st.divider()
    st.subheader("나이대별로 많이 빌린 책")
    sel_age = st.radio("나이대", list(AGE_CODES.keys()), horizontal=True, index=3, key="pop_age")
    sel_gender = st.radio("성별", ["전체", "남성", "여성"], horizontal=True, key="pop_gender")

    # 최근 1년 (어제까지)
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=365)
    params = {"age": AGE_CODES[sel_age], "startDt": start.isoformat(),
              "endDt": end.isoformat(), "pageSize": 100}
    if sel_gender != "전체":
        params["gender"] = 0 if sel_gender == "남성" else 1
    res = call_api("loanItemSrch", **params)
    pop = [d["doc"] for d in res.get("docs", [])]

    if not pop:
        st.info("인기 도서 정보를 불러오지 못했어요.")
    else:
        left, right = st.columns(2)
        with left:
            st.markdown("**대출 순위 TOP 10**")
            for i, b in enumerate(pop[:10]):
                st.button(f"{b.get('ranking', i + 1)}위 · {b['bookname'].split(':')[0].strip()}",
                          key=f"pop_{i}", on_click=open_book, args=(b,))
        with right:
            st.markdown("**상위 100권의 주제 비율**")
            df = pd.DataFrame(pop)
            # 분류번호 첫 자리로 KDC 대분류 판단 (예: 813.7 → 8 → 문학)
            df["label"] = df["class_no"].astype(str).str.strip().str[:1].map(KDC_NAMES).fillna("미분류")
            df["loanCnt"] = df["loan_count"]
            show(to_df(df[["label", "loanCnt"]]), list(KDC_NAMES.values()) + ["미분류"])
        st.caption(f"{start} ~ {end} · 전국 공공도서관 대출 기준 · 주제 비율은 대출 건수 기준(KDC 대분류)")

if keyword:
    if mode == "제목으로 찾기":
        res = call_api("srchBooks", title=keyword, pageSize=10)
    else:
        res = call_api("srchBooks", keyword=keyword, pageSize=10)
    books = [d["doc"] for d in res.get("docs", [])]

    if not books:
        st.warning("검색 결과가 없어요. 다른 검색어로 해보세요.")
        st.stop()

    # 함께 빌린 책에서 이동해 온 경우엔 그 책을 보여줌
    jump = st.session_state.get("jump")
    if jump and st.session_state.get("jump_kw") == keyword:
        book = jump
        if st.button("← 검색 결과로 돌아가기"):
            st.session_state.pop("jump")
            st.rerun()
    else:
        options = {f"{b['bookname']} / {b['publisher']} ({b['publication_year']})": b for b in books}
        choice = st.selectbox("자세히 볼 책을 고르세요", list(options.keys()))
        book = options[choice]


    info = call_api("usageAnalysisList", isbn13=book["isbn13"])
    dtl = call_api("srchDtlList", isbn13=book["isbn13"], loaninfoYN="Y")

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
