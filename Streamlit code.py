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
    "Stock Value = stockQty × Price"
)


# =====================================================
# DATABASE CONFIGURATION
# =====================================================

SCHEMA_NAME = "public"

# PostgreSQL table name is case-sensitive
# and contains a space.
TABLE_NAME = "Stock overview"

CACHE_TTL = 300


# =====================================================
# DATABASE CONNECTION
# =====================================================

@st.cache_resource
def get_engine():

    database_url = st.secrets["DATABASE_URL"]

    engine = create_engine(
        database_url,
        pool_pre_ping=True,
        pool_recycle=1800,
        pool_size=5,
        max_overflow=5,
        connect_args={
            "connect_timeout": 15
        }
    )

    return engine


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
# LOAD STOCK VALUE BY PLANT
# =====================================================

@st.cache_data(
    ttl=CACHE_TTL,
    show_spinner="Loading stock values from PostgreSQL..."
)
def load_stock_value_by_plant():

    # PostgreSQL MONEY cannot be multiplied directly
    # by every numeric type without conversion.
    #
    # Price::numeric converts MONEY to NUMERIC.
    #
    # NULL prices are excluded from the calculation.
    #
    # Aggregation happens directly in PostgreSQL,
    # avoiding unnecessary loading of raw records.

    query = text("""
        SELECT
            TRIM(plant) AS "Plant",

            SUM(
                stockQty::NUMERIC
                *
                Price::NUMERIC
            ) AS "Stock Value",

            COUNT(*) AS "Total Records",

            COUNT(*) FILTER (
                WHERE Price IS NULL
            ) AS "Missing Prices"

        FROM public."Stock overview"

        WHERE
            plant IS NOT NULL
            AND TRIM(plant) <> ''

        GROUP BY
            TRIM(plant)

        ORDER BY
            "Stock Value" DESC NULLS LAST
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

    load_stock_value_by_plant.clear()

    st.rerun()


# =====================================================
# LOAD DATA
# =====================================================

try:

    stock_df = load_stock_value_by_plant()

except SQLAlchemyError as e:

    st.error(
        "Unable to retrieve stock values from "
        'public."Stock overview".'
    )

    st.exception(e)

    st.stop()


if stock_df.empty:

    st.warning(
        "No stock records found in the database."
    )

    st.stop()


# =====================================================
# PREPARE DATA
# =====================================================

stock_df["Stock Value"] = pd.to_numeric(
    stock_df["Stock Value"],
    errors="coerce"
)

stock_df["Total Records"] = pd.to_numeric(
    stock_df["Total Records"],
    errors="coerce"
).fillna(0)

stock_df["Missing Prices"] = pd.to_numeric(
    stock_df["Missing Prices"],
    errors="coerce"
).fillna(0)


# =====================================================
# FILTER BY PLANT
# =====================================================

st.sidebar.subheader("Filters")


available_plants = sorted(
    stock_df["Plant"]
    .dropna()
    .unique()
    .tolist()
)


selected_plants = st.sidebar.multiselect(
    "Select Plant",
    options=available_plants,
    default=available_plants
)


filtered_df = stock_df[
    stock_df["Plant"].isin(selected_plants)
].copy()


# =====================================================
# HANDLE MISSING PRICES
# =====================================================

# For visualization, missing aggregate values are
# represented as zero.
#
# This does not modify the PostgreSQL database.

filtered_df["Stock Value"] = (
    filtered_df["Stock Value"]
    .fillna(0)
)


# =====================================================
# SORT STOCK VALUES
# =====================================================

filtered_df = filtered_df.sort_values(
    "Stock Value",
    ascending=False
)


# =====================================================
# HORIZONTAL BAR CHART
# =====================================================

st.subheader(
    "📊 Total Stock Value by Plant"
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
        title="Stock Value Distribution by Plant",
        hover_data={
            "Stock Value": ":,.2f",
            "Total Records": True,
            "Missing Prices": True
        }
    )

    fig.update_layout(
        xaxis_title="Total Stock Value",
        yaxis_title="Plant",

        height=max(
            450,
            len(filtered_df) * 50
        ),

        showlegend=False,
        coloraxis_showscale=False,

        yaxis={
            "categoryorder": "total ascending"
        },

        margin=dict(
            l=30,
            r=100,
            t=60,
            b=50
        ),

        plot_bgcolor="rgba(0,0,0,0)",

        paper_bgcolor="rgba(0,0,0,0)"
    )

    fig.update_traces(
        texttemplate="%{x:,.2f}",
        textposition="outside",
        cliponaxis=False,

        hovertemplate=(
            "<b>Plant:</b> %{y}<br>"
            "<b>Stock Value:</b> %{x:,.2f}"
            "<extra></extra>"
        )
    )

    fig.update_xaxes(
        tickformat=",.0f",
        showgrid=True,
        zeroline=True
    )

    fig.update_yaxes(
        title=None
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
# DATA QUALITY WARNING
# =====================================================

if not filtered_df.empty:

    missing_prices = int(
        filtered_df["Missing Prices"].sum()
    )

    if missing_prices > 0:

        st.warning(
            f"{missing_prices:,} stock records have "
            "NULL prices and are excluded from "
            "the stock value calculation."
        )


# =====================================================
# DASHBOARD FOOTER
# =====================================================

st.divider()

st.caption(
    'Source: PostgreSQL | public."Stock overview"'
)

st.caption(
    "Calculation: SUM(stockQty × Price) "
    "grouped by plant."
)

st.caption(
    "Data is cached for 5 minutes. "
    "Click Refresh Data to retrieve the latest values."
)
