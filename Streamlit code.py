import streamlit as st
import pandas as pd
import plotly.express as px

from sqlalchemy import create_engine, inspect, text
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
    "Stock Value = stockQty × Price | PostgreSQL"
)


# =====================================================
# DATABASE CONFIGURATION
# =====================================================

SCHEMA_NAME = "public"

# This view includes the Price column from the
# material price database.
# Change to "material_overview" if Price is stored there.
TABLE_NAME = "v_material_overview_with_price"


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

    st.error("Unable to connect to PostgreSQL.")
    st.stop()


# =====================================================
# IDENTIFY DATABASE COLUMNS
# =====================================================

def normalize_column(name):

    return "".join(
        char.lower()
        for char in str(name)
        if char.isalnum()
    )


def find_column(columns, candidates):

    normalized = {
        normalize_column(col): col
        for col in columns
    }

    for candidate in candidates:

        key = normalize_column(candidate)

        if key in normalized:
            return normalized[key]

    return None


# =====================================================
# GET DATABASE STRUCTURE
# =====================================================

@st.cache_data(ttl=300)
def get_table_columns():

    inspector = inspect(engine)

    columns = inspector.get_columns(
        TABLE_NAME,
        schema=SCHEMA_NAME
    )

    return [col["name"] for col in columns]


# =====================================================
# IDENTIFY REQUIRED FIELDS
# =====================================================

try:

    columns = get_table_columns()

except SQLAlchemyError:

    st.error(
        f"Unable to access {SCHEMA_NAME}.{TABLE_NAME}."
    )

    st.stop()


plant_col = find_column(
    columns,
    [
        "plant",
        "Plant",
        "Plant Code",
        "plantCode",
        "plant_code"
    ]
)


stock_col = find_column(
    columns,
    [
        "stockQty",
        "Stock Qty",
        "stock_quantity",
        "Stock Quantity"
    ]
)


price_col = find_column(
    columns,
    [
        "Price",
        "Item Price",
        "itemPrice"
    ]
)


# =====================================================
# VALIDATE REQUIRED FIELDS
# =====================================================

missing_columns = []

if plant_col is None:
    missing_columns.append("Plant")

if stock_col is None:
    missing_columns.append("stockQty")

if price_col is None:
    missing_columns.append("Price")


if missing_columns:

    st.error(
        "Required columns not found: "
        + ", ".join(missing_columns)
    )

    st.info(
        "Available columns: "
        + ", ".join(columns)
    )

    st.stop()


# =====================================================
# LOAD DATA FROM POSTGRESQL
# =====================================================

@st.cache_data(
    ttl=300,
    show_spinner="Calculating stock value by plant..."
)
def load_stock_value_by_plant():

    preparer = engine.dialect.identifier_preparer

    safe_schema = preparer.quote(SCHEMA_NAME)
    safe_table = preparer.quote(TABLE_NAME)

    safe_plant = preparer.quote(plant_col)
    safe_stock = preparer.quote(stock_col)
    safe_price = preparer.quote(price_col)

    # Convert numeric text fields to NUMERIC.
    # Empty strings are treated as NULL.
    #
    # The multiplication and aggregation are
    # performed directly in PostgreSQL.

    query = text(f"""
        WITH stock_data AS (
            SELECT
                NULLIF(
                    TRIM({safe_plant}::TEXT),
                    ''
                ) AS plant,

                NULLIF(
                    TRIM({safe_stock}::TEXT),
                    ''
                )::NUMERIC AS stock_qty,

                NULLIF(
                    TRIM({safe_price}::TEXT),
                    ''
                )::NUMERIC AS price

            FROM {safe_schema}.{safe_table}
        )

        SELECT
            plant AS "Plant",

            SUM(
                COALESCE(stock_qty, 0)
                *
                COALESCE(price, 0)
            ) AS "Stock Value"

        FROM stock_data

        WHERE plant IS NOT NULL

        GROUP BY plant

        ORDER BY "Stock Value" DESC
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
    get_table_columns.clear()

    st.rerun()


# =====================================================
# LOAD STOCK VALUE
# =====================================================

try:

    stock_df = load_stock_value_by_plant()

except SQLAlchemyError:

    st.error(
        "Unable to calculate stock value from PostgreSQL. "
        "Verify that stockQty and Price contain valid "
        "numeric values."
    )

    st.stop()


if stock_df.empty:

    st.warning(
        "No stock information available."
    )

    st.stop()


# =====================================================
# PREPARE DATA
# =====================================================

stock_df["Stock Value"] = pd.to_numeric(
    stock_df["Stock Value"],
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
# SORT STOCK VALUE
# =====================================================

filtered_df = filtered_df.sort_values(
    "Stock Value",
    ascending=False
)


# =====================================================
# HORIZONTAL BAR CHART
# =====================================================

st.subheader("📊 Total Stock Value by Plant")


if not filtered_df.empty:

    fig = px.bar(
        filtered_df,
        x="Stock Value",
        y="Plant",
        orientation="h",
        text="Stock Value",
        color="Stock Value",
        color_continuous_scale="Blues",
        title="Stock Value Distribution by Plant"
    )

    fig.update_layout(
        xaxis_title="Total Stock Value",
        yaxis_title="Plant",
        height=max(
            450,
            len(filtered_df) * 45
        ),
        showlegend=False,
        coloraxis_showscale=False,
        yaxis={
            "categoryorder": "total ascending"
        },
        margin=dict(
            l=20,
            r=80,
            t=60,
            b=40
        )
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
        tickformat=",.0f"
    )

    st.plotly_chart(
        fig,
        use_container_width=True
    )

else:

    st.warning(
        "No stock data available for the selected plants."
    )


# =====================================================
# DASHBOARD FOOTER
# =====================================================

st.divider()

st.caption(
    f"Source: PostgreSQL | "
    f"{SCHEMA_NAME}.{TABLE_NAME}"
)

st.caption(
    "Stock Value = stockQty × Price. "
    "Values are aggregated by plant."
)

st.caption(
    "Data cache expires after 5 minutes. "
    "Click Refresh Data to retrieve updated information."
)
