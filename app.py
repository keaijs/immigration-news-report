import streamlit as st
import pandas as pd
import altair as alt
import json
from datetime import datetime

st.set_page_config(
    page_title="출입국 여론분석 대시보드",
    layout="wide",
)

st.title("출입국 여론분석 대시보드")

# -------------------------------------------------------------------
# 1. JSON 파일 두 개 로딩 (서버/레포에 미리 올려둔 것)
# -------------------------------------------------------------------
JSON_PATH_OLD = "immigration_dashboard_old.json"   # 예전 JSON
JSON_PATH_NEW = "immigration_dashboard_new.json"   # 출입국외국인청 JSON

@st.cache_data
def load_json_file(path):
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError(f"{path} JSON 루트가 배열이 아닙니다.")
    return data

@st.cache_data
def normalize_articles(json_list, dataset_name="dataset"):
    MIN_DATE = "2010-01-01"

    records = []
    for a in json_list:
        # 날짜 필드 후보들
        raw_date = (
            a.get("date")
            or a.get("published_date")
            or a.get("published")
            or a.get("published_raw")
        )
        norm_date_str = None
        if raw_date:
            norm_date_str = str(raw_date)[:10]  # YYYY-MM-DD

        rec = {
            "title": a.get("title", ""),
            "link": a.get("link", ""),
            "source": a.get("source") or a.get("domain", ""),
            "category": a.get("category", "기타"),
            "sentiment": a.get("sentiment", "neutral"),
            "sent_score": a.get("sent_score", None),
            "keyword": a.get("keyword", ""),
            "date_str": norm_date_str,
            "dataset": dataset_name,
        }
        records.append(rec)

    df = pd.DataFrame(records)

    # 기본 필터
    df = df[df["title"].notna() & df["title"].ne("")]
    df = df[df["date_str"].notna()]
    df = df[df["date_str"] >= MIN_DATE]

    df["date"] = pd.to_datetime(df["date_str"], errors="coerce")
    df = df[df["date"].notna()]

    return df

try:
    data_old = load_json_file(JSON_PATH_OLD)
    data_new = load_json_file(JSON_PATH_NEW)

    df_old = normalize_articles(data_old, dataset_name="OLD")
    df_new = normalize_articles(data_new, dataset_name="NEW")

    # 👉 두 개를 합친 최종 데이터
    df = pd.concat([df_old, df_new], ignore_index=True)

except Exception as e:
    st.error(f"JSON 파일 로딩 중 오류가 발생했습니다: {e}")
    st.stop()

if df.empty:
    st.warning("데이터가 비어 있습니다.")
    st.stop()

# -------------------------------------------------------------------
# 2. 메타 정보
# -------------------------------------------------------------------
total_articles = len(df)
min_date = df["date"].min()
max_date = df["date"].max()
date_range_text = f"{min_date.date()} ~ {max_date.date()}"
last_updated = max_date.date()

col_meta1, col_meta2, col_meta3 = st.columns(3)
with col_meta1:
    st.metric("전체 기사 수", f"{total_articles:,}")
with col_meta2:
    st.metric("데이터 기간", date_range_text)
with col_meta3:
    st.metric("마지막 날짜(기준)", str(last_updated))

st.markdown("---")

# -------------------------------------------------------------------
# 3. 필터 UI (카테고리 / 논조 / 기간 / 연도 / 월)
# -------------------------------------------------------------------
st.sidebar.header("필터")

# 카테고리
cat_options = ["전체"] + sorted(df["category"].dropna().unique().tolist())
selected_cat = st.sidebar.selectbox("카테고리", cat_options)

# 논조
sent_options = ["전체", "positive", "neutral", "negative"]
sent_label_map = {
    "전체": "전체",
    "positive": "긍정",
    "neutral": "중립",
    "negative": "부정",
}
selected_sent = st.sidebar.selectbox("논조", sent_options, format_func=lambda x: sent_label_map[x])

# 기간 (최근 N일)
period_options = {
    "전체": "all",
    "최근 7일": "7",
    "최근 30일": "30",
    "최근 90일": "90",
}
selected_period_label = st.sidebar.selectbox("기간", list(period_options.keys()))
selected_period = period_options[selected_period_label]

# 연도
years = sorted(df["date"].dt.year.unique().tolist())
year_options = ["전체"] + [str(y) for y in years]
selected_year = st.sidebar.selectbox("연도", year_options)

# 월
month_options = ["전체"] + [f"{m:02d}" for m in range(1, 13)]
selected_month = st.sidebar.selectbox("월", month_options)

# -------------------------------------------------------------------
# 4. 필터 적용
# -------------------------------------------------------------------
df_filtered = df.copy()

# 카테고리
if selected_cat != "전체":
    df_filtered = df_filtered[df_filtered["category"] == selected_cat]

# 논조
if selected_sent != "전체":
    df_filtered = df_filtered[df_filtered["sentiment"] == selected_sent]

# 기간 (최근 N일: 전체 데이터의 max 날짜 기준)
if selected_period != "all":
    days = int(selected_period)
    global_max_date = df["date"].max()
    threshold = global_max_date - pd.Timedelta(days=days)
    df_filtered = df_filtered[
        (df_filtered["date"] >= threshold) & (df_filtered["date"] <= global_max_date)
    ]

# 연도
if selected_year != "전체":
    year_int = int(selected_year)
    df_filtered = df_filtered[df_filtered["date"].dt.year == year_int]

# 월
if selected_month != "전체":
    month_int = int(selected_month)
    df_filtered = df_filtered[df_filtered["date"].dt.month == month_int]

if df_filtered.empty:
    st.warning("조건에 해당하는 기사가 없습니다. 필터를 조정해보세요.")
    st.stop()

# -------------------------------------------------------------------
# 5. KPI (필터 적용된 데이터 기준)
# -------------------------------------------------------------------
kpi_total = len(df_filtered)
sent_counts = df_filtered["sentiment"].value_counts().to_dict()
pos = sent_counts.get("positive", 0)
neu = sent_counts.get("neutral", 0)
neg = sent_counts.get("negative", 0)

col_kpi1, col_kpi2 = st.columns(2)
with col_kpi1:
    st.subheader("선택된 조건의 기사 수")
    st.markdown(f"### {kpi_total:,} 개")
    sub_range = f"{df_filtered['date'].min().date()} ~ {df_filtered['date'].max().date()}"
    st.caption(sub_range)

with col_kpi2:
    st.subheader("논조 분포 (긍정 / 중립 / 부정)")
    st.markdown(f"### {pos} / {neu} / {neg}")
    if kpi_total > 0:
        pos_pct = pos / kpi_total * 100
        neu_pct = neu / kpi_total * 100
        neg_pct = neg / kpi_total * 100
        st.caption(
            f"긍정 {pos_pct:.1f}%, 중립 {neu_pct:.1f}%, 부정 {neg_pct:.1f}%"
        )
    else:
        st.caption("-")

st.markdown("---")

# -------------------------------------------------------------------
# 6. 차트들
# -------------------------------------------------------------------
col_chart1, col_chart2 = st.columns(2)

# 6-1 카테고리 분포
with col_chart1:
    st.markdown("#### 카테고리별 기사 분포")
    cat_df = (
        df_filtered.groupby("category")
        .size()
        .reset_index(name="count")
        .sort_values("count", ascending=False)
    )
    chart_cat = (
        alt.Chart(cat_df)
        .mark_bar()
        .encode(
            x=alt.X("category:N", sort="-y", title="카테고리"),
            y=alt.Y("count:Q", title="기사 수"),
            tooltip=["category", "count"],
        )
        .properties(height=300)
    )
    st.altair_chart(chart_cat, use_container_width=True)

# 6-2 논조 분포
with col_chart2:
    st.markdown("#### 논조 분포")
    sent_df = (
        df_filtered.groupby("sentiment")
        .size()
        .reset_index(name="count")
    )
    sent_df["sent_label"] = sent_df["sentiment"].map(
        {"positive": "긍정", "neutral": "중립", "negative": "부정"}
    )
    chart_sent = (
        alt.Chart(sent_df)
        .mark_arc(innerRadius=50)
        .encode(
            theta="count:Q",
            color=alt.Color(
                "sent_label:N",
                scale=alt.Scale(
                    domain=["긍정", "중립", "부정"],
                    range=["#22c55e", "#eab308", "#f97316"],
                ),
                legend=alt.Legend(title="논조"),
            ),
            tooltip=["sent_label", "count"],
        )
        .properties(height=300)
    )
    st.altair_chart(chart_sent, use_container_width=True)

# 6-3 날짜별 기사 추이
st.markdown("#### 날짜별 기사 추이")
timeline_df = (
    df_filtered.groupby("date")
    .size()
    .reset_index(name="count")
    .sort_values("date")
)
chart_time = (
    alt.Chart(timeline_df)
    .mark_line()
    .encode(
        x=alt.X("date:T", title="날짜"),
        y=alt.Y("count:Q", title="기사 수"),
        tooltip=["date:T", "count"],
    )
    .properties(height=280)
)
st.altair_chart(chart_time, use_container_width=True)

# 6-4 날짜별 논조 추이
st.markdown("#### 날짜별 논조 추이")
tone_df = (
    df_filtered.groupby(["date", "sentiment"])
    .size()
    .reset_index(name="count")
)
tone_df["sent_label"] = tone_df["sentiment"].map(
    {"positive": "긍정", "neutral": "중립", "negative": "부정"}
)
chart_tone = (
    alt.Chart(tone_df)
    .mark_line()
    .encode(
        x=alt.X("date:T", title="날짜"),
        y=alt.Y("count:Q", title="기사 수"),
        color=alt.Color(
            "sent_label:N",
            scale=alt.Scale(
                domain=["긍정", "중립", "부정"],
                range=["#22c55e", "#eab308", "#f97316"],
            ),
            legend=alt.Legend(title="논조"),
        ),
        tooltip=["date:T", "sent_label:N", "count:Q"],
    )
    .properties(height=280)
)
st.altair_chart(chart_tone, use_container_width=True)

# -------------------------------------------------------------------
# 7. 기사 테이블
# -------------------------------------------------------------------
st.markdown("#### 기사 상세 목록")

show_all = st.checkbox("전체 보기", value=False, help="체크 해제 시 상위 50개만 표시합니다.")

# --------------------------
# 데이터 구성
# --------------------------
df_table = df_filtered.sort_values("date", ascending=False).copy()
df_table["날짜"] = df_table["date"].dt.date.astype(str)

# 링크 + 마우스 오버 + 링크 없음 처리
def make_title_cell(row):
    if row["link"]:
        return f'<a class="article-link" href="{row["link"]}" target="_blank">{row["title"]}</a>'
    else:
        return f'<span class="no-link">링크 없음</span>'

df_table["제목"] = df_table.apply(make_title_cell, axis=1)
df_table["카테고리"] = df_table["category"]
df_table["논조"] = df_table["sentiment"].map({"positive":"긍정","neutral":"중립","negative":"부정"})
df_table["출처"] = df_table["source"]

show_cols = ["날짜", "제목", "카테고리", "논조", "출처"]
display_df = df_table[show_cols]

# --------------------------
# 50개 제한 적용
# --------------------------
if not show_all and len(display_df) > 50:
    st.caption(f"필터 적용 후 총 {len(display_df)}개 기사 중 상위 50개만 표시합니다.")
    display_df = display_df.head(50)
else:
    st.caption(f"필터 적용 후 총 {len(display_df)}개 기사 표시")

# --------------------------
# CSS (마우스 오버 + 링크 스타일)
# --------------------------
table_css = """
<style>
table.dataframe tbody tr:hover {
    background-color: #f0f8ff !important;  /* 마우스 오버 배경색 */
}

a.article-link {
    color: #0066cc;
    text-decoration: none;
    font-weight: 500;
}

a.article-link:hover {
    text-decoration: underline;
}

span.no-link {
    color: #999;
    font-style: italic;
}
</style>
"""

st.markdown(table_css, unsafe_allow_html=True)

# --------------------------
# HTML 테이블 출력
# --------------------------
html_table = display_df.to_html(escape=False, index=False)
st.markdown(html_table, unsafe_allow_html=True)
