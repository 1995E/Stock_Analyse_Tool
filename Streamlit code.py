import streamlit as st
import pandas as pd
import plotly.express as px

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError


# =====================================================
# STREAMLIT CONFIGURATION
# =====================================================

st.set_page_config(
    page_title="Material Stock Dashboard",
    page_icon="📊",
    layout="wide"
)

st.title("📊 Material Stock Dashboard")

st.caption(
    "Material stock distribution by plant | PostgreSQL"
)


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

except Exception as e:

    st.error("Unable to connect to PostgreSQL.")
    st.stop()


# =====================================================
# DATABASE CONFIGURATION
# =====================================================

SCHEMA_NAME = "public"

TABLE_NAME = "material_overview"


# =====================================================
# GET TABLE COLUMNS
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
# IDENTIFY DATABASE COLUMNS
# =====================================================

def find_column(columns, candidates):

    normalized_columns = {
        str(col).lower().replace("_", "").replace(" ", ""): col
        for col in columns
    }

    for candidate in candidates:

        normalized_candidate = (
            candidate.lower()
            .replace("_", "")
            .replace(" ", "")
        )

        if normalized_candidate in normalized_columns:

            return normalized_columns[normalized_candidate]

    return None


# =====================================================
# LOAD DATA FROM POSTGRESQL
# =====================================================

@st.cache_data(ttl=300, show_spinner="Loading material stock data...")
def load_material_data():

    query = text("""
        SELECT *
        FROM public.material_overview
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

    load_material_data.clear()
    get_table_columns.clear()

    st.rerun()


# =====================================================
# LOAD MATERIAL OVERVIEW
# =====================================================

try:

    df = load_material_data()

except SQLAlchemyError as e:

    st.error(
        "Unable to load material_overview from PostgreSQL."
    )

    st.stop()


if df.empty:

    st.warning(
        "The material_overview table contains no records."
    )

    st.stop()


# =====================================================
# IDENTIFY REQUIRED COLUMNS
# =====================================================

columns = df.columns.tolist()


material_col = find_column(
    columns,
    [
        "materialNumber",
        "Material Number",
        "Material n°",
        "material_number",
        "material"
    ]
)


plant_col = find_column(
    columns,
    [
        "Plant",
        "Plant Code",
        "PlantCode",
        "plant_code",
        "plant"
    ]
)


stock_col = find_column(
    columns,
    [
        "Stock Quantity",
        "StockQuantity",
        "stock_quantity",
        "Stock Qty",
        "StockQty",
        "Unrestricted Stock",
        "UnrestrictedStock",
        "Available Stock",
        "AvailableStock",
        "Total Stock",
        "TotalStock",
        "Stock"
    ]
)


# =====================================================
# VALIDATE REQUIRED COLUMNS
# =====================================================

if material_col is None:

    st.error(
        "Material number column not found in material_overview."
    )

    st.stop()


if plant_col is None:

    st.error(
        "Plant column not found in material_overview."
    )

    st.stop()


# =====================================================
# PREPARE MATERIAL DATA
# =====================================================

data = df.copy()

data[material_col] = (
    data[material_col]
    .astype("string")
    .str.strip()
)

data[plant_col] = (
    data[plant_col]
    .astype("string")
    .str.strip()
)


# Remove invalid records

data = data.dropna(
    subset=[
        material_col,
        plant_col
    ]
)

data = data[
    (data[material_col] != "") &
    (data[plant_col] != "")
].copy()


# =====================================================
# PREPARE STOCK QUANTITY
# =====================================================

if stock_col is not None:

    data[stock_col] = pd.to_numeric(
        data[stock_col],
        errors="coerce"
    ).fillna(0)

else:

    st.info(
        "Stock quantity column not detected. "
        "The dashboard will display unique material counts."
    )


# =====================================================
# SIDEBAR FILTERS
# =====================================================

st.sidebar.subheader("Filters")


available_plants = sorted(
    data[plant_col].dropna().unique().tolist()
)


selected_plants = st.sidebar.multiselect(
    "Select Plant",
    options=available_plants,
    default=available_plants
)


material_search = st.sidebar.text_input(
    "Search Material Number",
    placeholder="Enter material number"
)


# =====================================================
# APPLY FILTERS
# =====================================================

filtered_df = data[
    data[plant_col].isin(selected_plants)
].copy()


if material_search:

    filtered_df = filtered_df[
        filtered_df[material_col]
        .str.contains(
            material_search,
            case=False,
            na=False,
            regex=False
        )
    ]


# =====================================================
# AGGREGATE MATERIAL STOCK BY PLANT
# =====================================================

stock_by_plant = (
    filtered_df
    .groupby(plant_col)
    .agg(
        Unique_Materials=(
            material_col,
            "nunique"
        )
    )
    .reset_index()
)


# =====================================================
# AGGREGATE STOCK QUANTITY
# =====================================================

if stock_col is not None:

    quantity_by_plant = (
        filtered_df
        .groupby(plant_col)[stock_col]
        .sum()
        .reset_index()
    )

    quantity_by_plant.columns = [
        plant_col,
        "Total_Stock_Quantity"
    ]

    stock_by_plant = stock_by_plant.merge(
        quantity_by_plant,
        on=plant_col,
        how="left"
    )


# =====================================================
# SORT RESULTS
# =====================================================

stock_by_plant = stock_by_plant.sort_values(
    "Unique_Materials",
    ascending=False
)


# =====================================================
# DASHBOARD KPIs
# =====================================================

st.subheader("📌 Material Stock Overview")


col1, col2, col3 = st.columns(3)


with col1:

    st.metric(
        "Unique Materials",
        f"{filtered_df[material_col].nunique():,}"
    )


with col2:

    st.metric(
        "Total Plants",
        f"{filtered_df[plant_col].nunique():,}"
    )


with col3:

    if stock_col is not None:

        total_stock = filtered_df[stock_col].sum()

        st.metric(
            "Total Stock Quantity",
            f"{total_stock:,.2f}"
        )

    else:

        st.metric(
            "Material Records",
            f"{len(filtered_df):,}"
        )


st.divider()


# =====================================================
# HORIZONTAL BAR CHART
# UNIQUE MATERIALS BY PLANT
# =====================================================

st.subheader(
    "📊 Number of Unique Materials by Plant"
)


if not stock_by_plant.empty:

    fig_materials = px.bar(
        stock_by_plant,
        x="Unique_Materials",
        y=plant_col,
        orientation="h",
        text="Unique_Materials",
        color="Unique_Materials",
        color_continuous_scale="Blues",
        title="Material Distribution by Plant"
    )

    fig_materials.update_layout(
        xaxis_title="Number of Unique Materials",
        yaxis_title="Plant",
        height=max(
            450,
            len(stock_by_plant) * 40
        ),
        showlegend=False,
        coloraxis_showscale=False,
        yaxis={
            "categoryorder": "total ascending"
        },
        margin=dict(
            l=20,
            r=20,
            t=60,
            b=20
        )
    )

    fig_materials.update_traces(
        textposition="outside",
        cliponaxis=False
    )

    st.plotly_chart(
        fig_materials,
        use_container_width=True
    )

else:

    st.warning(
        "No material data available for the selected filters."
    )


# =====================================================
# HORIZONTAL BAR CHART
# TOTAL STOCK QUANTITY BY PLANT
# =====================================================

if stock_col is not None:

    st.divider()

    st.subheader(
        "📊 Total Stock Quantity by Plant"
    )

    if not stock_by_plant.empty:

        quantity_chart = stock_by_plant.sort_values(
            "Total_Stock_Quantity",
            ascending=False
        )

        fig_quantity = px.bar(
            quantity_chart,
            x="Total_Stock_Quantity",
            y=plant_col,
            orientation="h",
            text="Total_Stock_Quantity",
            color="Total_Stock_Quantity",
            color_continuous_scale="Greens",
            title="Stock Quantity Distribution by Plant"
        )

        fig_quantity.update_layout(
            xaxis_title="Total Stock Quantity",
            yaxis_title="Plant",
            height=max(
                450,
                len(quantity_chart) * 40
            ),
            showlegend=False,
            coloraxis_showscale=False,
            yaxis={
                "categoryorder": "total ascending"
            },
            margin=dict(
                l=20,
                r=20,
                t=60,
                b=20
            )
        )

        fig_quantity.update_traces(
            texttemplate="%{x:,.2f}",
            textposition="outside",
            cliponaxis=False
        )

        st.plotly_chart(
            fig_quantity,
            use_container_width=True
        )


# =====================================================
# DASHBOARD FOOTER
# =====================================================

st.divider()

st.caption(
    "Source: PostgreSQL | public.material_overview"
)

st.caption(
    "Data is automatically refreshed every 5 minutes "
    "when the application reruns, or manually using "
    "the Refresh Data button."
)
