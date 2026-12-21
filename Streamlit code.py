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

