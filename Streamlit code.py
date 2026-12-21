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
    "Unique Materials | Stock Value = stockQty × Price"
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

    engine = create_engine(
        database_url,
        pool_pre_ping=True,
        pool_recycle=1800,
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
# UNIQUE MATERIALS ONLY
# =====================================================

@st.cache_data(
    ttl=CACHE_TTL,
    show_spinner="Calculating stock value by plant..."
)
def load_stock_value_by_plant():

    query = text("""
        WITH material_data AS (

            SELECT
                TRIM("plant") AS plant,

                NULLIF(
                    TRIM("materialNumber"),
                    ''
                ) AS material_number,

                COALESCE(
                    "stockQty",
                    0
                )::NUMERIC AS stock_qty,

                "Price"::NUMERIC AS price

            FROM public."Stock overview"

            WHERE
                "plant" IS NOT NULL
                AND TRIM("plant") <> ''

        ),

        ranked_materials AS (

            SELECT
                plant,
                material_number,
                stock_qty,
                price,

                ROW_NUMBER() OVER (

                    PARTITION BY
                        plant,
                        material_number

                    ORDER BY
                        CASE
                            WHEN price IS NOT NULL
                            THEN 0
                            ELSE 1
                        END,

                        stock_qty DESC,

                        price DESC NULLS LAST

                ) AS row_num

            FROM material_data

            WHERE material_number IS NOT NULL

        ),

        unique_materials AS (

            SELECT
                plant,
                material_number,
                stock_qty,
                price

            FROM ranked_materials

            WHERE row_num = 1

        )

        SELECT
            plant AS "Plant",

            SUM(
                stock_qty * price
            ) AS "Stock Value",

            COUNT(*) AS "Unique Materials",

            COUNT(*) FILTER (
                WHERE price IS NULL
            ) AS "Missing Prices"

        FROM unique_materials

        GROUP BY plant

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

stock_df["Unique Materials"] = pd.to_numeric(
    stock_df["Unique Materials"],
    errors="coerce"
).fillna(0)

stock_df["Missing Prices"] = pd.to_numeric(
    stock_df["Missing Prices"],
    errors="coerce"
).fillna(0)

stock_df["Plant"] = (
    stock_df["Plant"]
    .astype("string")
    .str.strip()
)


# =====================================================
# PLANT FILTER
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
# HANDLE NULL STOCK VALUES
# =====================================================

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
        custom_data=[
            "Unique Materials",
            "Missing Prices"
        ]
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
        r=110,
        t=60,
        b=50
    )
)
