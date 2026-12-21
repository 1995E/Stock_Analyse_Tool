import streamlit as st
import pandas as pd
import plotly.express as px

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError


# =====================================================
# STREAMLIT CONFIGURATION
# =====================================================

st.set_page_config(
    page_title="Material Distribution Dashboard",
    page_icon="📊",
    layout="wide"
)

st.title("📊 Unique Materials by Plant")

st.caption(
    "PostgreSQL | Stock overview | "
    "Distinct Material Numbers by Plant"
)


# =====================================================
# DATABASE CONFIGURATION
# =====================================================

SCHEMA_NAME = "public"
TABLE_NAME = "Stock overview"

CACHE_TTL = 300


# =====================================================
# DATABASE CONNECTION
# =====================================================

@st.cache_resource
def get_engine():

    database_url = st.secrets["DATABASE_URL"]

    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_recycle=1800,
        connect_args={
            "connect_timeout": 15
        }
    )


try:

    engine = get_engine()

    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))

    st.sidebar.success("PostgreSQL Connected")

except Exception:

    st.error(
        "Unable to connect to PostgreSQL. "
        "Verify DATABASE_URL in Streamlit secrets."
    )

    st.stop()


# =====================================================
# LOAD UNIQUE MATERIALS BY PLANT
# =====================================================

@st.cache_data(
    ttl=CACHE_TTL,
    show_spinner="Counting unique materials by plant..."
)
def load_unique_materials():

    query = text("""
        SELECT
            TRIM("plant") AS "Plant",

            COUNT(
                DISTINCT NULLIF(
                    TRIM("materialNumber"),
                    ''
                )
            ) AS "Unique Materials"

        FROM public."Stock overview"

        WHERE
            "plant" IS NOT NULL
            AND TRIM("plant") <> ''

        GROUP BY
            TRIM("plant")

        ORDER BY
            "Unique Materials" DESC
    """)

    with engine.connect() as conn:

        df = pd.read_sql_query(
            query,
            conn
        )

    return df


# =====================================================
# SIDEBAR
# =====================================================

st.sidebar.header("Dashboard Controls")


if st.sidebar.button(
    "🔄 Refresh Data",
    use_container_width=True
):

    load_unique_materials.clear()

    st.rerun()


# =====================================================
# LOAD DATA
# =====================================================

try:

    df = load_unique_materials()

except SQLAlchemyError as e:

    st.error(
        "Unable to retrieve unique materials "
        'from public."Stock overview".'
    )

    st.exception(e)

    st.stop()


if df.empty:

    st.warning(
        "No material information available."
    )

    st.stop()


# =====================================================
# PREPARE DATA
# =====================================================

df["Plant"] = (
    df["Plant"]
    .astype("string")
    .str.strip()
)


df["Unique Materials"] = pd.to_numeric(
    df["Unique Materials"],
    errors="coerce"
).fillna(0).astype(int)


# =====================================================
# PLANT FILTER
# =====================================================

st.sidebar.subheader("Filters")


available_plants = sorted(
    df["Plant"]
    .dropna()
    .unique()
    .tolist()
)


selected_plants = st.sidebar.multiselect(
    "Select Plant",
    options=available_plants,
    default=available_plants
)


filtered_df = df[
    df["Plant"].isin(selected_plants)
].copy()


# =====================================================
# SORT RESULTS
# =====================================================

filtered_df = filtered_df.sort_values(
    "Unique Materials",
    ascending=False
)


# =====================================================
# DASHBOARD KPIs
# =====================================================

total_material_plant_combinations = (
    filtered_df["Unique Materials"].sum()
)

total_plants = filtered_df["Plant"].nunique()


col1, col2 = st.columns(2)


with col1:

    st.metric(
        "Total Material-Plant Combinations",
        f"{total_material_plant_combinations:,}"
    )


with col2:

    st.metric(
        "Total Plants",
        f"{total_plants:,}"
    )


st.divider()


# =====================================================
# HORIZONTAL BAR CHART
# UNIQUE MATERIALS BY PLANT
# =====================================================

st.subheader(
    "📊 Number of Unique Materials by Plant"
)


if not filtered_df.empty:

    fig = px.bar(
        filtered_df,
        x="Unique Materials",
        y="Plant",
        orientation="h",
        text="Unique Materials",
        color="Unique Materials",
        color_continuous_scale="Blues",
        title="Material Distribution by Plant"
    )

    fig.update_layout(
        xaxis_title="Number of Unique Materials",
        yaxis_title=None,

        height=max(
            550,
            len(filtered_df) * 42
        ),

        showlegend=False,
        coloraxis_showscale=False,

        yaxis=dict(
            categoryorder="total ascending"
        ),

        margin=dict(
            l=40,
            r=120,
            t=60,
            b=50
        )
    )

    fig.update_traces(
        texttemplate="%{x:,.0f}",
        textposition="outside",
        cliponaxis=False,

        hovertemplate=(
            "<b>Plant:</b> %{y}<br>"
            "<b>Unique Materials:</b> %{x:,.0f}"
            "<extra></extra>"
        )
    )

    fig.update_xaxes(
        tickformat=",.0f",
        showgrid=True
    )

    st.plotly_chart(
        fig,
        use_container_width=True
    )

else:

    st.warning(
        "No material data available "
        "for the selected plants."
    )


# =====================================================
# DASHBOARD FOOTER
# =====================================================

st.divider()

st.caption(
    'Source: PostgreSQL | public."Stock overview"'
)

st.caption(
    'Calculation: COUNT(DISTINCT "materialNumber") '
    "grouped by plant."
)

st.caption(
    "Each material is counted once per plant. "
    "The same material may be counted in multiple plants."
)

st.caption(
    "Data is cached for 5 minutes. "
    "Click Refresh Data to retrieve updated information."
)
