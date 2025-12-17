
# streamlit run app.py
import streamlit as st
import pandas as pd
import numpy as np
import altair as alt
from io import BytesIO

st.set_page_config(page_title="Littering & Fly-tipping FOI Dashboard", layout="wide")

# ---------- Helpers ----------
QUESTION_MAP = {
    "Councils": "Council",
    "Q. 1": "Litter fines issued (Y/N)",
    "Q. 2": "Litter FPN fine level (£)",
    "Q. 3": "Enforcement type",
    "Q. 4": "Littering FPNs issued (2024/25)",
    "Q. 5": "Parking PCNs issued (2024/25)",
    "Q. 6": "Litter bins now",
    "Q. 7": "Litter bins 10y ago",
    "Q. 8": "Bins removed (10y)",
    "Q. 9": "Litter clearance spend 24/25 vs 14/15 (£)",
    "Q. 10": "People caught fly-tipping (2024)",
    "Q. 11": "Fly-tipping FPNs issued (2024)",
    "Q. 12": "Fly-tipping FPNs paid",
    "Q. 13": "Fly-tipping prosecutions",
    "Q. 14": "Fly-tipping custodial sentences",
    "Q. 15": "Standard fly-tipping FPN (£)",
    "Q. 16": "Vehicles seized/destroyed (fly-tipping)",
}

NUMERIC_COLS = [
    "Litter FPN fine level (£)",
    "Littering FPNs issued (2024/25)",
    "Parking PCNs issued (2024/25)",
    "Litter bins now",
    "Litter bins 10y ago",
    "Bins removed (10y)",
    "Litter clearance spend 24/25 vs 14/15 (£)",
    "People caught fly-tipping (2024)",
    "Fly-tipping FPNs issued (2024)",
    "Fly-tipping FPNs paid",
    "Fly-tipping prosecutions",
    "Fly-tipping custodial sentences",
    "Standard fly-tipping FPN (£)",
    "Vehicles seized/destroyed (fly-tipping)",
]

def load_data(uploaded_file=None):
    # Try default path first
    default_path = "/mnt/data/FOI playground.xlsx"
    path = None
    if uploaded_file is not None:
        path = uploaded_file
    else:
        try:
            path = default_path
        except Exception:
            path = None

    if path is None:
        return None

    df = pd.read_excel(path, sheet_name="Responses")
    # Rename columns where possible
    col_map = {c: QUESTION_MAP.get(c, c) for c in df.columns}
    df = df.rename(columns=col_map)

    # Clean values: unify strings like "Not known", "not known", etc. to NaN
    for c in df.columns:
        if df[c].dtype == "object":
            df[c] = df[c].replace(
                {
                    "Not known": np.nan,
                    "not known": np.nan,
                    "Unknown": np.nan,
                    "unknown": np.nan,
                    "N/A": np.nan,
                    "na": np.nan,
                    "": np.nan,
                }
            )

    # Convert numeric columns
    for c in NUMERIC_COLS:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")

    # Normalise Enforcement type
    if "Enforcement type" in df.columns:
        df["Enforcement type"] = df["Enforcement type"].str.strip().str.title()

    # Normalise Y/N
    if "Litter fines issued (Y/N)" in df.columns:
        df["Litter fines issued (Y/N)"] = (
            df["Litter fines issued (Y/N)"].astype(str).str.strip().str.title()
        )
        df["Litter fines issued (Y/N)"] = df["Litter fines issued (Y/N)"].replace(
            {"Nan": np.nan}
        )

    # Derived metrics
    if {"Fly-tipping FPNs paid", "Fly-tipping FPNs issued (2024)"}.issubset(df.columns):
        df["Fly-tipping FPN payment rate"] = (
            df["Fly-tipping FPNs paid"] / df["Fly-tipping FPNs issued (2024)"]
        )

    if {"Litter bins now", "Litter bins 10y ago"}.issubset(df.columns):
        df["Bin change (now - 10y)"] = df["Litter bins now"] - df["Litter bins 10y ago"]
        with np.errstate(divide="ignore", invalid="ignore"):
            df["Bin change (%)"] = (df["Bin change (now - 10y)"] / df["Litter bins 10y ago"]) * 100

    return df

def kpi(label, value, help_txt=None):
    st.metric(label, value if value is not None else "—", help=help_txt)

def alt_bar(data, x, y, tooltip=None, sort="-y"):
    tooltip = tooltip or [x, y]
    chart = (
        alt.Chart(data)
        .mark_bar()
        .encode(
            x=alt.X(x, sort=sort),
            y=alt.Y(y),
            tooltip=tooltip,
        )
        .properties(height=300)
        .interactive()
    )
    return chart

def alt_scatter(data, x, y, tooltip=None):
    tooltip = tooltip or [x, y, "Council"]
    chart = (
        alt.Chart(data)
        .mark_circle(size=80, opacity=0.8)
        .encode(
            x=x,
            y=y,
            tooltip=tooltip,
            color="Enforcement type:N" if "Enforcement type" in data.columns else alt.value("steelblue"),
        )
        .properties(height=350)
        .interactive()
    )
    return chart

def download_df(df, filename="filtered_data.csv"):
    csv = df.to_csv(index=False).encode("utf-8")
    st.download_button("Download filtered data (CSV)", data=csv, file_name=filename, mime="text/csv")

# ---------- Sidebar ----------
st.sidebar.header("Data Source")
uploaded = st.sidebar.file_uploader("Upload FOI Excel (optional)", type=["xlsx", "xls"])
df = load_data(uploaded)

if df is None:
    st.warning("Please upload the Excel file or place it at /mnt/data/FOI playground.xlsx")
    st.stop()

# Filters
st.sidebar.header("Filters")

council_search = st.sidebar.text_input("Search council name")
enforcement_types = sorted([x for x in df["Enforcement type"].dropna().unique().tolist()]) if "Enforcement type" in df.columns else []
selected_types = st.sidebar.multiselect("Enforcement type", options=enforcement_types, default=enforcement_types)

fine_min, fine_max = (int(np.nanmin(df["Litter FPN fine level (£)"])) if "Litter FPN fine level (£)" in df.columns and not df["Litter FPN fine level (£)"].dropna().empty else 0,
                      int(np.nanmax(df["Litter FPN fine level (£)"])) if "Litter FPN fine level (£)" in df.columns and not df["Litter FPN fine level (£)"].dropna().empty else 500)
fine_range = st.sidebar.slider("Litter fine level (£)", min_value=0, max_value=max(fine_max, 500), value=(fine_min, max(fine_max, 500)))

only_issuing = st.sidebar.checkbox("Only councils issuing litter fines", value=False)

# Apply filters
mask = pd.Series([True] * len(df))
if council_search:
    mask &= df["Council"].str.contains(council_search, case=False, na=False)
if selected_types and "Enforcement type" in df.columns:
    mask &= df["Enforcement type"].isin(selected_types)
if "Litter FPN fine level (£)" in df.columns:
    mask &= df["Litter FPN fine level (£)"].between(fine_range[0], fine_range[1], inclusive="both")
if only_issuing and "Litter fines issued (Y/N)" in df.columns:
    mask &= df["Litter fines issued (Y/N)"].eq("Yes")

fdf = df[mask].copy()

# ---------- Header ----------
st.title("🧹 Littering & Fly-tipping FOI Dashboard")
st.caption("Interactive exploration of local authority enforcement, fines, bins, costs and fly‑tipping outcomes.")

# ---------- Tabs ----------
tabs = st.tabs(["Overview", "Littering", "Fly‑tipping", "Bins & Costs", "Council Explorer", "Data"])

# ---- OVERVIEW ----
with tabs[0]:
    left, right = st.columns([2, 1])
    with left:
        st.subheader("At a glance")
        total_councils = len(fdf)
        issuing_pct = None
        if "Litter fines issued (Y/N)" in fdf.columns and total_councils:
            issuing_pct = (fdf["Litter fines issued (Y/N)"].eq("Yes").sum() / total_councils) * 100

        col1, col2, col3 = st.columns(3)
        with col1:
            kpi("Councils (filtered)", f"{total_councils:,}")
        with col2:
            kpi("% issuing litter fines", f"{issuing_pct:.1f}%" if issuing_pct is not None else None)
        with col3:
            if "Litter FPN fine level (£)" in fdf.columns:
                kpi("Median litter FPN level", f"£{int(np.nanmedian(fdf['Litter FPN fine level (£)'])):,}")
            else:
                kpi("Median litter FPN level", None)

        # Enforcement type share
        if "Enforcement type" in fdf.columns and not fdf["Enforcement type"].dropna().empty:
            counts = fdf["Enforcement type"].value_counts(dropna=True).reset_index()
            counts.columns = ["Enforcement type", "Count"]
            st.altair_chart(alt_bar(counts, x="Enforcement type:N", y="Count:Q", tooltip=["Enforcement type","Count"]), use_container_width=True)

    with right:
        st.subheader("Downloads")
        download_df(fdf)

# ---- LITTERING ----
with tabs[1]:
    st.subheader("Littering enforcement & fines")

    cols = st.columns(3)
    with cols[0]:
        total_fpns = fdf["Littering FPNs issued (2024/25)"].sum() if "Littering FPNs issued (2024/25)" in fdf.columns else np.nan
        kpi("Total littering FPNs (filtered)", f"{int(total_fpns):,}" if pd.notna(total_fpns) else None)
    with cols[1]:
        if "Littering FPNs issued (2024/25)" in fdf.columns:
            mean_fpns = np.nanmean(fdf["Littering FPNs issued (2024/25)"])
            kpi("Avg littering FPNs per council", f"{mean_fpns:,.1f}")
    with cols[2]:
        if "Litter FPN fine level (£)" in fdf.columns:
            kpi("Max litter FPN level", f"£{int(np.nanmax(fdf['Litter FPN fine level (£)'])):,}")

    # Top/bottom councils by littering FPNs
    if "Littering FPNs issued (2024/25)" in fdf.columns:
        topN = st.slider("Show top/bottom N councils by littering FPNs", 5, 30, 10)
        rank_df = fdf[["Council", "Littering FPNs issued (2024/25)", "Enforcement type", "Litter FPN fine level (£)"]].dropna(subset=["Littering FPNs issued (2024/25)"])
        top = rank_df.sort_values("Littering FPNs issued (2024/25)", ascending=False).head(topN)
        bottom = rank_df.sort_values("Littering FPNs issued (2024/25)", ascending=True).head(topN)

        st.markdown("**Top councils by littering FPNs**")
        st.dataframe(top.reset_index(drop=True), use_container_width=True)
        st.markdown("**Bottom councils by littering FPNs**")
        st.dataframe(bottom.reset_index(drop=True), use_container_width=True)

        # Scatter: fine level vs FPNs
        if {"Litter FPN fine level (£)", "Littering FPNs issued (2024/25)"}.issubset(fdf.columns):
            scatter_df = rank_df.dropna(subset=["Litter FPN fine level (£)", "Littering FPNs issued (2024/25)"])
            st.altair_chart(
                alt_scatter(
                    scatter_df,
                    x=alt.X("Litter FPN fine level (£):Q", title="Litter fine level (£)"),
                    y=alt.Y("Littering FPNs issued (2024/25):Q", title="Littering FPNs issued"),
                    tooltip=["Council","Enforcement type","Litter FPN fine level (£)","Littering FPNs issued (2024/25)"]
                ),
                use_container_width=True
            )

# ---- FLY-TIPPING ----
with tabs[2]:
    st.subheader("Fly‑tipping enforcement")

    cols = st.columns(4)
    if "Fly-tipping FPNs issued (2024)" in fdf.columns:
        with cols[0]:
            kpi("FPNs issued (fly‑tipping)", f"{int(fdf['Fly-tipping FPNs issued (2024)'].sum()):,}")
    if "Fly-tipping FPNs paid" in fdf.columns:
        with cols[1]:
            kpi("FPNs paid (fly‑tipping)", f"{int(fdf['Fly-tipping FPNs paid'].sum()):,}")
    if {"Fly-tipping FPNs paid", "Fly-tipping FPNs issued (2024)"}.issubset(fdf.columns):
        with cols[2]:
            rate = (fdf["Fly-tipping FPNs paid"].sum() / fdf["Fly-tipping FPNs issued (2024)"].sum()) if fdf["Fly-tipping FPNs issued (2024)"].sum() else np.nan
            kpi("Payment rate (fly‑tipping)", f"{rate*100:.1f}%" if pd.notna(rate) else None)
    if "Fly-tipping prosecutions" in fdf.columns:
        with cols[3]:
            kpi("Prosecutions (fly‑tipping)", f"{int(fdf['Fly-tipping prosecutions'].sum()):,}")

    # League table
    show_cols = [c for c in ["Council","Enforcement type","Fly-tipping FPNs issued (2024)","Fly-tipping FPNs paid","Fly-tipping FPN payment rate","Fly-tipping prosecutions","Fly-tipping custodial sentences","Vehicles seized/destroyed (fly-tipping)","Standard fly-tipping FPN (£)"] if c in fdf.columns]
    st.dataframe(fdf[show_cols].sort_values(by=show_cols[2], ascending=False), use_container_width=True)

# ---- BINS & COSTS ----
with tabs[3]:
    st.subheader("Bins & litter‑clearance costs")

    cols = st.columns(3)
    if "Litter bins now" in fdf.columns:
        with cols[0]:
            kpi("Total bins now", f"{int(fdf['Litter bins now'].sum(skipna=True)):,}")
    if "Bin change (now - 10y)" in fdf.columns:
        with cols[1]:
            delta_mean = np.nanmean(fdf["Bin change (now - 10y)"])
            kpi("Avg change in bins (10y)", f"{delta_mean:,.1f}")
    if "Litter clearance spend 24/25 vs 14/15 (£)" in fdf.columns:
        with cols[2]:
            kpi("Reported spend figure (sum)", f"£{int(fdf['Litter clearance spend 24/25 vs 14/15 (£)'].sum(skipna=True)):,}")

    if {"Council","Litter bins now","Litter bins 10y ago","Bin change (now - 10y)","Bin change (%)"}.issubset(fdf.columns):
        bin_df = fdf[["Council","Litter bins now","Litter bins 10y ago","Bin change (now - 10y)","Bin change (%)"]].dropna(subset=["Litter bins now","Litter bins 10y ago"])
        st.altair_chart(
            alt_bar(bin_df.sort_values("Bin change (now - 10y)", ascending=False).head(25),
                    x="Council:N", y="Bin change (now - 10y):Q",
                    tooltip=["Council","Litter bins now","Litter bins 10y ago","Bin change (now - 10y)","Bin change (%)"]),
            use_container_width=True
        )

# ---- COUNCIL EXPLORER ----
with tabs[4]:
    st.subheader("Council explorer")
    selected = st.selectbox("Select a council", options=["(choose)"] + sorted(fdf["Council"].dropna().unique().tolist()))
    if selected and selected != "(choose)":
        row = fdf.loc[fdf["Council"] == selected]
        st.dataframe(row, use_container_width=True)
        # Small profile
        cols = st.columns(3)
        with cols[0]:
            if "Litter FPN fine level (£)" in fdf.columns:
                kpi("Litter fine level", f"£{int(row['Litter FPN fine level (£)'].iloc[0])}" if pd.notna(row['Litter FPN fine level (£)'].iloc[0]) else "—")
            if "Enforcement type" in fdf.columns:
                kpi("Enforcement type", row["Enforcement type"].iloc[0] if pd.notna(row["Enforcement type"].iloc[0]) else "—")
        with cols[1]:
            if "Littering FPNs issued (2024/25)" in fdf.columns:
                val = row["Littering FPNs issued (2024/25)"].iloc[0]
                kpi("Littering FPNs (24/25)", f"{int(val):,}" if pd.notna(val) else "—")
            if "Parking PCNs issued (2024/25)" in fdf.columns:
                val = row["Parking PCNs issued (2024/25)"].iloc[0]
                kpi("Parking PCNs (24/25)", f"{int(val):,}" if pd.notna(val) else "—")
        with cols[2]:
            if "Fly-tipping FPNs issued (2024)" in fdf.columns:
                val = row["Fly-tipping FPNs issued (2024)"].iloc[0]
                kpi("Fly‑tipping FPNs (2024)", f"{int(val):,}" if pd.notna(val) else "—")
            if "Fly-tipping prosecutions" in fdf.columns:
                val = row["Fly-tipping prosecutions"].iloc[0]
                kpi("Prosecutions (fly‑tipping)", f"{int(val):,}" if pd.notna(val) else "—")

# ---- DATA ----
with tabs[5]:
    st.subheader("Filtered data")
    st.dataframe(fdf, use_container_width=True)
    download_df(fdf)
