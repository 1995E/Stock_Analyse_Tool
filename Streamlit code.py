import streamlit as st
import pandas as pd
import plotly.express as px

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError


# =====================================================
# STREAMLIT CONFIGURATION
# =====================================================

st.set_page_config(
    page_title="Stock Value Dashboard",
    page_icon="📊",
    layout="wide"
)

st.title("📊 Stock Value by Plant")

st.caption(
    "PostgreSQL | Stock overview | "
    "Unique Materials | Stock Value Analysis"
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
# PLANT CONFIGURATION
# BASED ON EXCEL REPORT
# =====================================================

PLANT_ORDER = [
    "GIRASSOL",
    "DALIA",
    "CLOV",
    "PAZFLOR",
    "BLOC17-STOCKS TIERS",
    "CHEMICAL AND OCTG",
    "BLOC32-YARD CHIMIQUE AND OCTG",
    "TEPA (BLOC 32) KAOMBO",
    "TEPA (Block 17/06)",
    "BLOC32-STOCKS TIERS",
    "GENERAL DIVISION",
    "BLOC17/06-STOCKS TIERS",
    "BLOC20-STOCKS TIERS",
    "BLOC25-STOCKS TIERS",
    "BLOC40-STOCKS TIERS",
    "BLOC 48 - BASE",
    "BLOC 25 - BASE",
    "BLOC 40 - BASE",
    "BLOC 20 - BASE"
]


# =====================================================
# LOAD STOCK VALUE FROM POSTGRESQL
# UNIQUE MATERIALS PER PLANT
# =====================================================

@st.cache_data(
    ttl=CACHE_TTL,
    show_spinner="Loading stock valuation..."
)
def load_stock_value():

    query = text("""
        WITH material_data AS (

            SELECT
                TRIM("plant") AS plant,

                NULLIF(
                    TRIM("materialNumber"),
                    ''
                ) AS material_number,

                "Stock value"::NUMERIC AS stock_value,

                COALESCE(
                    "stockQty",
                    0
                ) AS stock_qty

            FROM public."Stock overview"

            WHERE
                "plant" IS NOT NULL
                AND TRIM("plant") <> ''

        ),

        ranked_materials AS (

            SELECT
                plant,
                material_number,
                stock_value,
                stock_qty,

                ROW_NUMBER() OVER (

                    PARTITION BY
                        plant,
                        material_number

                    ORDER BY
                        stock_value DESC NULLS LAST,
                        stock_qty DESC

                ) AS row_num

            FROM material_data

            WHERE material_number IS NOT NULL

        ),

        unique_materials AS (

            SELECT
                plant,
                material_number,
                stock_value

            FROM ranked_materials

            WHERE row_num = 1

        )

        SELECT
            plant AS "Plant",

            SUM(
                COALESCE(stock_value, 0)
            ) AS "Stock Value",

            COUNT(*) AS "Unique Materials"

        FROM unique_materials

        GROUP BY plant

        ORDER BY "Stock Value" DESC
    """)

    with engine.connect() as conn:

        return pd.read_sql_query(
            query,
            conn
        )


# =====================================================
# SIDEBAR
# =====================================================

st.sidebar.header("Dashboard Controls")


if st.sidebar.button(
    "🔄 Refresh Data",
    use_container_width=True
):

    load_stock_value.clear()

    st.rerun()


# =====================================================
# LOAD DATABASE INFORMATION
# =====================================================

try:

    df = load_stock_value()

except SQLAlchemyError as e:

    st.error(
        "Unable to load stock valuation from PostgreSQL."
    )

    st.exception(e)

    st.stop()


if df.empty:

    st.warning(
        "No stock valuation information available."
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


df["Stock Value"] = pd.to_numeric(
    df["Stock Value"],
    errors="coerce"
).fillna(0)


df["Unique Materials"] = pd.to_numeric(
    df["Unique Materials"],
    errors="coerce"
).fillna(0)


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
# SORT BY STOCK VALUE
# =====================================================

filtered_df = filtered_df.sort_values(
    "Stock Value",
    ascending=False
)


# =====================================================
# DASHBOARD KPIs
# =====================================================

total_stock_value = filtered_df["Stock Value"].sum()

total_plants = filtered_df["Plant"].nunique()

total_unique_materials = filtered_df[
    "Unique Materials"
].sum()


col1, col2, col3 = st.columns(3)


with col1:

    st.metric(
        "Total Stock Value",
        f"$ {total_stock_value:,.2f}"
    )


with col2:

    st.metric(
        "Total Plants",
        f"{total_plants:,}"
    )


with col3:

    st.metric(
        "Material-Plant Combinations",
        f"{total_unique_materials:,.0f}"
    )


st.divider()


# =====================================================
# HORIZONTAL BAR CHART
# =====================================================

st.subheader(
    "📊 Stock Value Distribution by Plant"
)


if not filtered_df.empty:

    fig = px.bar(
        filtered_df,
        x="Stock Value",
        y="Plant",
        orientation="h",
        text="Stock Value",
        color="Stock Value",
        color_continuous_scale="Blues",
        custom_data=[
            "Unique Materials"
        ]
    )

    fig.update_layout(
        title="Total Stock Value by Plant",

        xaxis_title="Stock Value (USD)",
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
            r=150,
            t=60,
            b=50
        )
    )

    fig.update_traces(
        texttemplate="$ %{x:,.2f}",
        textposition="outside",
        cliponaxis=False,

        hovertemplate=(
            "<b>Plant:</b> %{y}<br>"
            "<b>Stock Value:</b> $ %{x:,.2f}<br>"
            "<b>Unique Materials:</b> "
            "%{customdata[0]:,.0f}"
            "<extra></extra>"
        )
    )

    fig.update_xaxes(
        tickprefix="$ ",
        tickformat=",.0f",
        showgrid=True
    )

    st.plotly_chart(
        fig,
        use_container_width=True
    )

else:

    st.warning(
        "No stock information available "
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
    "Calculation: SUM(Stock value), "
    "considering each materialNumber once per plant."
)

st.caption(
    "Data is cached for 5 minutes. "
    "Click Refresh Data to retrieve updated values."
)
