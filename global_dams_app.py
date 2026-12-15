"""Global Dams Explorer: interactive, geographic and predictive analysis of GDAT v1."""
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import numpy as np
import plotly.express as px
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_squared_error, r2_score
import seaborn as sns
import streamlit as st

st.set_page_config(page_title="Global Dams Explorer", layout="wide")

PURPOSE_FIXES = {
    "Water supply": "Water Supply",
    "Flood control": "Flood Control",
    "Other/Not Specified": "Other",
}
DATA_FILENAMES = (
    "GDAT_v1_dams.csv",
    "GDAT_v1_dams.xlsx - GDAT_v1_dams.csv",
)

# High-contrast neon colors.
PURPOSE_COLORS = {
    "Hydroelectricity": "#00E5FF",  # cyan
    "Flood Control": "#FFB020",     # amber
    "Irrigation": "#B388FF",        # violet
    "Water Supply": "#39FFA5",     # green
    "Recreation": "#FF55C3",       # pink
    "Livestock": "#F7FA58",        # lime
    "Navigation": "#FF6F61",       # coral
    "Fisheries": "#55A7FF",        # blue
    "Other": "#E1E6EE",            # light neutral for unspecified purpose
}
PLOT_BG = "#090F1C"
AXIS_BG = "#111A2B"
PLOT_TEXT = "#F2F6FC"
TICK_TEXT = "#D1D9E5"
GRID_COLOR = "#46556D"


def style_dark_plot(fig, ax):
    """Dark background for Matplotlib."""
    fig.patch.set_facecolor(PLOT_BG)
    ax.set_facecolor(AXIS_BG)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRID_COLOR, linewidth=0.65, alpha=0.55)

    ax.tick_params(axis="both", colors="#FFFFFF")
    ax.title.set_color("#FFFFFF")
    ax.xaxis.label.set_color("#FFFFFF")
    ax.yaxis.label.set_color("#FFFFFF")

    for spine in ax.spines.values():
        spine.set_color(GRID_COLOR)

    legend = ax.get_legend()
    if legend is not None:
        legend.get_frame().set_facecolor(AXIS_BG)
        legend.get_frame().set_edgecolor(GRID_COLOR)
        legend.get_title().set_color("#FFFFFF")

        for item in legend.get_texts():
            item.set_color("#FFFFFF")


def style_dark_plotly(fig):
    """Dark background for Plotly."""
    fig.update_layout(
        paper_bgcolor=PLOT_BG,
        plot_bgcolor=AXIS_BG,
        font=dict(color="#FFFFFF"),
        title_font=dict(color="#FFFFFF"),
        legend=dict(
            font=dict(color="#FFFFFF"),
            title=dict(font=dict(color="#FFFFFF"))
        )
    )

    fig.update_xaxes(
        tickfont=dict(color="#FFFFFF"),
        title_font=dict(color="#FFFFFF"),
        gridcolor=GRID_COLOR
    )

    fig.update_yaxes(
        tickfont=dict(color="#FFFFFF"),
        title_font=dict(color="#FFFFFF"),
        gridcolor=GRID_COLOR
    )


def unavailable_purposes(selected_names, available_data, selected_data):
    available = set(available_data["Main_P_Map"].dropna())
    counts = selected_data["Main_P_Map"].value_counts()
    return [
        f"{purpose} ({int(counts.get(purpose, 0))} matching records)"
        for purpose in selected_names
        if purpose not in available
    ]


@st.cache_data(show_spinner="Loading dam data...")
def load_and_clean(source):
    raw = pd.read_csv(source, low_memory=False)
    needed = ["Admin0", "Continent", "Main_P_Map", "Height", "Volume_Rep", "Lat", "Long"]
    missing = [column for column in needed if column not in raw.columns]
    if missing:
        raise ValueError(f"Missing columns in CSV: {', '.join(missing)}")

    data = raw[needed].copy()
    data["Main_P_Map"] = data["Main_P_Map"].replace(PURPOSE_FIXES)
    data["Height"] = pd.to_numeric(data["Height"], errors="coerce")

    # This particular GDAT v1 CSV has 15 decimal places after a decimal comma.
    # Example: '15,400000000000000' means 15.4 million m³.
    # The conversion below is specific to this export format.
    data["Volume_Rep"] = (
        pd.to_numeric(
            data["Volume_Rep"].astype("string").str.replace(",", "", regex=False),
            errors="coerce",
        ) / 10**15
    ).astype("float64")
    # The original GDAT CSV stores coordinates with eight decimal places.
    for col in ["Lat", "Long"]:
        data[col] = pd.to_numeric(
            data[col].astype("string").str.replace(",", "", regex=False),
            errors="coerce",
        ) / 10**8
    return data


def valid_coordinates(data):
    return data[data["Lat"].between(-90, 90) & data["Long"].between(-180, 180)].copy()


@st.cache_data(show_spinner="Evaluating regression models...")
def evaluate_models(data):
    # Same complete-case sample, features and split as the final notebook.
    model_df = valid_coordinates(data)
    model_df["Main_P_Map"] = model_df["Main_P_Map"].fillna("Unknown")
    model_df = model_df[(model_df["Height"] > 0) & (model_df["Volume_Rep"] > 0)]
    model_df = model_df.dropna(subset=["Continent"]).copy()
    if len(model_df) < 10:
        return None
    y = np.log10(model_df["Volume_Rep"])
    X = pd.get_dummies(model_df[["Height", "Main_P_Map", "Continent"]],
                       columns=["Main_P_Map", "Continent"], dtype=int)
    X_train, X_val, y_train, y_val = train_test_split(
        X, y, test_size=0.2, random_state=42)
    features = {
        "Height": ["Height"],
        "Height + Purpose": ["Height"] + [c for c in X.columns if c.startswith("Main_P_Map_")],
        "Height + Purpose + Continent": X.columns.tolist(),
    }
    rows = []
    for name, cols in features.items():
        model = LinearRegression()
        model.fit(X_train[cols], y_train)
        y_pred = model.predict(X_val[cols])
        rows.append({"Model": name, "RMSE": np.sqrt(mean_squared_error(y_val, y_pred)),
                     "R²": r2_score(y_val, y_pred)})
    errors = model_df.loc[X_val.index, ["Main_P_Map", "Admin0", "Continent"]].copy()
    errors["Actual"] = y_val
    errors["Predicted"] = y_pred
    errors["Squared_Error"] = (errors["Actual"] - errors["Predicted"])**2
    summary = errors.groupby("Main_P_Map")["Squared_Error"].agg(Count="count", MSE="mean")
    summary["RMSE"] = np.sqrt(summary["MSE"])
    return pd.DataFrame(rows), errors, summary[["Count", "RMSE"]].sort_values("RMSE"), len(X_train), len(X_val)


st.title("Global Dams Explorer")
st.write(
    "**Questions:** How do dam characteristics and geographic distributions differ by purpose? "
    "Do purpose and continent improve reservoir capacity prediction beyond height alone?"
)
st.caption(
    "Source: Global Dam Watch (GDAT v1). Each record represents a dam. "
    "Intended audience: students, researchers, and water-infrastructure planners."
)

with st.sidebar:
    st.header("Filters")
    uploaded = st.file_uploader("Upload GDAT v1 dams CSV", type="csv")
    st.caption("Use the original, unconverted GDAT v1 CSV. Numeric conversion is performed automatically.")

local_csv = next(
    (p for name in DATA_FILENAMES if (p := Path(__file__).with_name(name)).exists()),
    None,
)
source = uploaded if uploaded is not None else local_csv
if source is None:
    st.info("Upload the GDAT v1 dams CSV in the sidebar to begin.")
    st.stop()

try:
    df = load_and_clean(source)
except (ValueError, pd.errors.ParserError, UnicodeDecodeError) as error:
    st.error(f"Could not read the CSV: {error}")
    st.stop()

countries = sorted(df["Admin0"].dropna().unique().tolist())
purposes = sorted(df["Main_P_Map"].dropna().unique().tolist())

with st.sidebar:
    selected_country = st.selectbox("Country", ["All countries"] + countries)
    selected_purposes = st.multiselect(
        "Dam purpose", purposes, default=purposes,
        help="EDA1–EDA3 update with these filters. EDA4 evaluates a fixed global sample.",
    )

if not selected_purposes:
    st.warning("Select at least one dam purpose.")
    st.stop()

selected = df[df["Main_P_Map"].isin(selected_purposes)].copy()
if selected_country != "All countries":
    selected = selected[selected["Admin0"] == selected_country]
if selected.empty:
    st.warning("No records match the current filters.")
    st.stop()

# EDA1 needs observed height only; EDA2 needs both measurements.
height_df = selected[selected["Height"] > 0].copy()
capacity_df = selected[
    (selected["Height"] > 0) & (selected["Volume_Rep"] > 0)
].copy()

map_df = valid_coordinates(selected)
col1, col2, col3, col4 = st.columns(4)
col1.metric("Dam records selected", f"{len(selected):,}")
col2.metric("With height (EDA1)", f"{len(height_df):,}")
col3.metric("With height and capacity (EDA2)", f"{len(capacity_df):,}")

col4.metric("With valid coordinates (EDA3)", f"{len(map_df):,}")
height_tab, capacity_tab, geo_tab, prediction_tab = st.tabs([
    "EDA1 — Height by purpose", "EDA2 — Height vs. capacity",
    "EDA3 — Geographic analysis", "EDA4 — Predictive analysis"
])

with height_tab:
    st.subheader("How do dam heights differ across purposes?")
    missing_height_purposes = unavailable_purposes(
        selected_purposes, height_df, selected
    )
    if missing_height_purposes:
        st.warning(
            "Not displayed in EDA1: " + ", ".join(missing_height_purposes)
            + ". There are no matching records with positive measured height "
            "for these purposes. This does not mean such dams do not exist."
        )
    if height_df.empty:
        st.info("No positive height measurements are available for this selection.")
    else:
        height_summary = (
            height_df.groupby("Main_P_Map")["Height"]
            .agg(
                Count="count", Median="median",
                Q1=lambda x: x.quantile(0.25),
                Q3=lambda x: x.quantile(0.75),
            )
            .sort_values("Median", ascending=False)
        )
        height_summary["IQR"] = height_summary["Q3"] - height_summary["Q1"]

        fig, ax = plt.subplots(figsize=(10, 5))
        sns.boxplot(
            data=height_df, x="Main_P_Map", y="Height", hue="Main_P_Map",
            order=height_summary.index, hue_order=height_summary.index,
            palette={p: PURPOSE_COLORS.get(p, "#E1E6EE") for p in height_summary.index}, dodge=False,
            boxprops={"edgecolor": "#E9F1FF", "linewidth": 1.25},
            whiskerprops={"color": "#E9F1FF", "linewidth": 1.2},
            capprops={"color": "#E9F1FF", "linewidth": 1.2},
            medianprops={"color": "#FFFFFF", "linewidth": 2.1},
            showfliers=False, ax=ax,
        )
        if ax.get_legend() is not None:
            ax.get_legend().remove()
        ax.set_title("Dam Height by Main Purpose")
        ax.set_xlabel("Main Purpose")
        ax.set_ylabel("Dam Height (m)")
        ax.tick_params(axis="x", rotation=30)
        style_dark_plot(fig, ax)
        fig.tight_layout()
        st.pyplot(fig)
        plt.close(fig)

        if len(height_summary) > 1:
            highest = height_summary.index[0]
            lowest = height_summary.index[-1]
            st.write(
                f"**In this selection:** {highest} has the highest median height "
                f"({height_summary.loc[highest, 'Median']:.1f} m); "
                f"{lowest} has the lowest "
                f"({height_summary.loc[lowest, 'Median']:.1f} m)."
            )
        st.caption(
            "Boxes show the middle 50% of measured heights; outlier markers are "
            "hidden for readability, not removed from the data."
        )
        with st.expander("View height statistics by purpose"):
            st.dataframe(height_summary.round(2), use_container_width=True)

with capacity_tab:
    st.subheader("Are taller dams associated with larger reservoirs?")
    missing_capacity_purposes = unavailable_purposes(
        selected_purposes, capacity_df, selected
    )
    if missing_capacity_purposes:
        st.warning(
            "Not displayed in EDA2: " + ", ".join(missing_capacity_purposes)
            + ". These selected purposes have no matching records with BOTH "
            "positive dam height and reported reservoir capacity under the current "
            "filters. This does not mean such dams do not exist."
        )
    if len(capacity_df) < 2:
        st.info("At least two dams with positive height and capacity are required.")
    else:
        rho = capacity_df["Height"].corr(
            capacity_df["Volume_Rep"], method="spearman"
        )
        st.metric(
            "Spearman correlation for this selection",
            f"{rho:.3f}" if pd.notna(rho) else "N/A",
        )
        st.caption(
            "Spearman correlation measures a rank-based association, not causation."
        )

        available_purposes = [
            purpose for purpose in selected_purposes
            if purpose in capacity_df["Main_P_Map"].unique()
        ]

        # Shared axes make purpose-specific relationships directly comparable.
        ncols = min(3, len(available_purposes))
        nrows = (len(available_purposes) + ncols - 1) // ncols
        fig, axes = plt.subplots(nrows, ncols, figsize=(4.1*ncols, 3.1*nrows),
                                 sharex=True, sharey=True, squeeze=False)
        for ax, purpose in zip(axes.flat, available_purposes):
            group = capacity_df[capacity_df["Main_P_Map"] == purpose]
            ax.scatter(group["Height"], group["Volume_Rep"],
                       color=PURPOSE_COLORS.get(purpose, "#E1E6EE"),
                       s=10, alpha=0.48, linewidths=0)
            ax.set_yscale("log")
            ax.set_title(f"{purpose} (n={len(group):,})")
            ax.set_xlabel("Height (m)")
            ax.set_ylabel("Capacity (million m³)")
            style_dark_plot(fig, ax)
        for ax in list(axes.flat)[len(available_purposes):]:
            ax.set_visible(False)
        fig.tight_layout()
        st.pyplot(fig)
        plt.close(fig)
        st.caption("All panels share the same axes. Separate panels reduce overlap and make differences between purposes easier to see.")

        if pd.notna(rho):
            strength = (
                "very weak" if abs(rho) < 0.2 else
                "weak" if abs(rho) < 0.4 else
                "moderate" if abs(rho) < 0.6 else "strong"
            )
            direction = "positive" if rho > 0 else "negative" if rho < 0 else "zero"
            place = selected_country if selected_country != "All countries" else "all countries"
            st.write(
                f"**What this means:** Among **{len(capacity_df):,} dams** "
                f"with usable height and capacity measurements in **{place}**, "
                f"Spearman correlation is **{rho:.3f}**, a **{strength} {direction}** "
                "rank-based association. Higher dams tend to be associated with "
                "larger reservoirs when the correlation is positive, but there is "
                "substantial variation between individual dams."
                if rho > 0 else
                f"**What this means:** Among **{len(capacity_df):,} dams** in "
                f"**{place}**, Spearman correlation is **{rho:.3f}**, a "
                f"**{strength} {direction}** rank-based association."
            )
            st.caption(
                "This is ONE correlation for all displayed purposes combined; "
                "it is not the correlation for each purpose separately. "
                "Use 'Compare correlations by dam purpose' below to see groups. "
                "These terms describe association strength, not causation."
            )
            if len(capacity_df) < 30:
                st.info("Interpret carefully: fewer than 30 usable dams are shown.")

        with st.expander("Compare correlations by dam purpose"):
            rows = []
            for purpose, group in capacity_df.groupby("Main_P_Map"):
                rows.append({
                    "Main purpose": purpose,
                    "Count": len(group),
                    "Spearman": group["Height"].corr(group["Volume_Rep"], method="spearman"),
                })
            corr_summary = pd.DataFrame(rows).set_index("Main purpose")
            st.dataframe(
                corr_summary.sort_values("Count", ascending=False).round(3),
                use_container_width=True,
            )
        if len(corr_summary.dropna(subset=["Spearman"])) > 1:
            reliable = corr_summary[corr_summary["Count"] >= 30].dropna(subset=["Spearman"])
            if len(reliable) > 1:
                strongest = reliable["Spearman"].abs().idxmax()
                weakest = reliable["Spearman"].abs().idxmin()
                st.write(f"**Purpose-specific patterns:** Among groups with at least 30 records, "
                         f"{strongest} has the strongest rank association "
                         f"({reliable.loc[strongest, 'Spearman']:.3f}) and {weakest} the weakest "
                         f"({reliable.loc[weakest, 'Spearman']:.3f}).")
        st.write("**Possible explanation:** Reservoir capacity also depends on valley shape, "
                 "reservoir area and design objectives. Flood-control storage may depend on "
                 "watershed conditions, while some recreation or navigation dams regulate existing "
                 "water bodies. These are hypotheses, not factors measured by this analysis.")
        st.caption(
            "Capacity uses a logarithmic display scale because values are strongly "
            "right-skewed; the underlying values are unchanged."
        )

with geo_tab:
    st.subheader("Where are dams located, and how do purposes vary geographically?")
    st.metric("Mapped share of selected records", f"{len(map_df)/len(selected):.1%}")
    st.caption(f"{len(selected)-len(map_df):,} selected records have missing or out-of-range coordinates and are not mapped.")
    if map_df.empty:
        st.info("No valid coordinates are available for this selection.")
    else:
        fig = px.scatter_geo(
            map_df, lat="Lat", lon="Long", color="Main_P_Map",
            color_discrete_map=PURPOSE_COLORS, hover_name="Admin0",
            hover_data={"Continent": True, "Height": ":.2f", "Volume_Rep": ":.2f",
                        "Lat": ":.5f", "Long": ":.5f"},
            projection="natural earth", template="plotly_dark", height=560,
            labels={"Main_P_Map": "Main purpose", "Volume_Rep": "Capacity (million m³)", "Height": "Height (m)"},
        )
        fig.update_traces(marker=dict(size=4 if len(map_df)>1500 else 7, opacity=0.65))
        fig.update_geos(showland=True, landcolor="#25364A", showocean=True,
                        oceancolor=PLOT_BG, showcountries=True, countrycolor="#65758A",
                        coastlinecolor="#8290A2", bgcolor=PLOT_BG,
                        fitbounds="locations" if selected_country != "All countries" else False)
        fig.update_layout(paper_bgcolor=PLOT_BG, margin=dict(l=5,r=5,t=10,b=5),
                          legend_title_text="Main purpose",
                          legend=dict(
                            font=dict(color="#FFFFFF"),
                            title=dict(font=dict(color="#FFFFFF"))
                        )
                    )
        style_dark_plotly(fig)
        st.plotly_chart(fig, use_container_width=True, theme=None)
        st.caption("Zoom, pan, hover over points, or click a legend item to hide a purpose. Dense areas may contain overlapping markers.")
        st.markdown("**Regional distribution by main purpose**")
        counts = pd.crosstab(map_df["Continent"], map_df["Main_P_Map"])
        if not counts.empty:
            regional = counts.div(counts.sum(axis=1), axis=0)*100
            fig = px.bar(regional.reset_index(), x="Continent", y=regional.columns.tolist(),
                         color_discrete_map=PURPOSE_COLORS, template="plotly_dark",
                         labels={"value":"Share of mapped dams (%)", "variable":"Main purpose"},
                         height=380)
            style_dark_plotly(fig)
            fig.update_layout(paper_bgcolor=PLOT_BG, plot_bgcolor=AXIS_BG,
                              yaxis_range=[0,100], legend_title_text="Main purpose",
                              legend=dict(
                                    font=dict(color="#FFFFFF"),
                                    title=dict(font=dict(color="#FFFFFF"))
                                )
                            )
            style_dark_plotly(fig)
            st.plotly_chart(fig, use_container_width=True, theme=None)
            with st.expander("View regional percentages and counts"):
                table = regional.round(1).copy()
                table.insert(0, "Mapped count", counts.sum(axis=1))
                st.dataframe(table, use_container_width=True)
                st.dataframe(counts, use_container_width=True)
            st.markdown("**What this means:**")
            for continent, row in regional.iterrows():
                dominant = row.idxmax()
                st.write(f"{continent}: {dominant} is the largest category "
                         f"({row[dominant]:.1f}% of {counts.loc[continent].sum():,} mapped dams).")
            if "Other" in regional.columns and (regional["Other"] > 50).any():
                st.info("A large share classified as Other limits interpretation of specific dam purposes in some regions.")
            st.caption("Percentages are calculated within each continent using the current country and purpose filters. "
                       "Records without a continent are omitted from the regional chart.")
        st.markdown("**Data limitations**")
        st.write("Map patterns reflect the coverage of GDAT, not necessarily the true density of all dams. "
                 "Coordinates were checked against geographic ranges, but individual locations and country boundaries "
                 "were not independently verified. Missing coordinates may change the mapped sample composition.")
        with st.expander("Compare selected records with mapped records by purpose"):
            coverage = pd.DataFrame({"Selected": selected["Main_P_Map"].value_counts(),
                                     "Mapped": map_df["Main_P_Map"].value_counts()}).fillna(0).astype(int)
            coverage["Mapped (%)"] = (100*coverage["Mapped"]/coverage["Selected"]).round(1)
            st.dataframe(coverage, use_container_width=True)

with prediction_tab:
    st.subheader("Do purpose and continent improve capacity predictions?")
    st.info("Global model evaluation: this tab uses the same fixed 80/20 split for all three models, independent of sidebar filters.")
    result = evaluate_models(df)
    if result is None:
        st.warning("Not enough complete records to evaluate the models.")
    else:
        metrics, errors, error_summary, n_train, n_val = result
        st.caption(f"Training: {n_train:,} dams | Validation: {n_val:,} dams | random_state=42. "
                   "All models use positive height and capacity, valid coordinates and known continent. "
                   "Purpose and continent are one-hot encoded; missing purpose is labeled Unknown.")
        st.markdown("**Model comparison**")
        st.dataframe(metrics.round(4), hide_index=True, use_container_width=True)
        base, second, final = (metrics.iloc[i] for i in range(3))
        c1, c2, c3 = st.columns(3)
        c1.metric("Model 3 R²", f"{final['R²']:.3f}", f"{final['R²']-base['R²']:+.3f} vs baseline")
        c2.metric("Model 3 RMSE", f"{final['RMSE']:.3f}", f"{final['RMSE']-base['RMSE']:+.3f} vs baseline", delta_color="inverse")
        c3.metric("Validation records", f"{n_val:,}")
        fig = px.bar(metrics, x="Model", y="R²", text_auto=".3f", template="plotly_dark", height=340)
        fig.update_traces(marker_color="#00E5FF")
        fig.update_layout(paper_bgcolor=PLOT_BG, plot_bgcolor=AXIS_BG, xaxis_title=None)
        style_dark_plotly(fig)
        st.plotly_chart(fig, use_container_width=True, theme=None)
        st.write(f"**What this means:** Adding purpose changes R² by {(second['R²']-base['R²'])*100:+.2f} percentage points; "
                 f"adding continent changes it by another {(final['R²']-second['R²'])*100:+.2f} points. "
                 f"RMSE changes from {base['RMSE']:.3f} to {final['RMSE']:.3f}. "
                 "Higher R² and lower RMSE indicate better validation performance.")
        st.caption("The target is log10(reported capacity in million m³). RMSE is in log10 units; R² describes variation on the log scale, not raw capacity.")
        st.markdown("**Actual vs. predicted — Model 3**")
        fig, ax = plt.subplots(figsize=(8, 5))
        ax.scatter(errors["Actual"], errors["Predicted"], color="#00E5FF", s=12, alpha=.35, linewidths=0)
        lo = min(errors["Actual"].min(), errors["Predicted"].min())
        hi = max(errors["Actual"].max(), errors["Predicted"].max())
        ax.plot([lo, hi], [lo, hi], "--", color="#FFB020", label="Perfect prediction")
        ax.set(xlabel="Actual log10 capacity", ylabel="Predicted log10 capacity", xlim=(lo,hi), ylim=(lo,hi))
        ax.legend()
        style_dark_plot(fig, ax)
        fig.tight_layout()
        st.pyplot(fig)
        plt.close(fig)
        st.caption("Points above the diagonal are overpredictions; points below are underpredictions.")
        st.markdown("**Error analysis by dam purpose — Model 3**")
        fig = px.bar(error_summary.reset_index(), x="RMSE", y="Main_P_Map", orientation="h",
                     color="Main_P_Map", color_discrete_map=PURPOSE_COLORS, text_auto=".3f",
                     hover_data=["Count"], template="plotly_dark", height=390,
                     labels={"Main_P_Map":"Main purpose", "RMSE":"Validation RMSE (log10 scale)"})
        fig.add_vline(x=final["RMSE"], line_dash="dash", line_color="#FFB020")
        fig.update_layout(paper_bgcolor=PLOT_BG, plot_bgcolor=AXIS_BG, showlegend=False,
                          yaxis=dict(autorange="reversed"))
        style_dark_plotly(fig)
        st.plotly_chart(fig, use_container_width=True, theme=None)
        st.dataframe(error_summary.round(3), use_container_width=True)
        low, high = error_summary.index[0], error_summary.index[-1]
        st.write(f"**What this means:** {low} has the lowest validation RMSE "
                 f"({error_summary.loc[low, 'RMSE']:.3f}, n={error_summary.loc[low, 'Count']:,}), "
                 f"while {high} has the highest ({error_summary.loc[high, 'RMSE']:.3f}, "
                 f"n={error_summary.loc[high, 'Count']:,}). Small groups should be interpreted carefully.")
        st.markdown("**Key findings and limitations**")
        if final["R²"] > base["R²"] and final["RMSE"] < base["RMSE"]:
            st.write(f"Purpose and continent together improve prediction over height alone. "
                     f"Model 3 explains {final['R²']:.1%} of validation variation in log capacity. "
                     f"Approximately {1-final['R²']:.1%} remains unexplained.")
        if second["R²"] - base["R²"] > final["R²"] - second["R²"] > 0:
            st.write("Purpose contributes a larger improvement in R² than the additional continent feature.")
        st.write("The models compare height alone with additional purpose and continent information. "
                 "Continent is a broad regional feature, not a detailed spatial or terrain model. "
                 "The model uses a common height slope across purposes; topography, reservoir geometry and "
                 "watershed characteristics are not included. Missing measurements may bias the sample. "
                 "The random validation split evaluates unseen records, not transfer to entirely new regions. "
                 "These estimates are exploratory and are not intended for engineering design.")
        st.caption("No independent test set or spatial cross-validation was used. All reported metrics are validation metrics.")

missing_rate = selected["Volume_Rep"].isna().mean() * 100
st.divider()
st.markdown("**Important data limitation**")
st.write(
    f"Reported reservoir capacity is missing for {missing_rate:.1f}% of the "
    f"{len(selected):,} selected records. Missingness varies by purpose and country, "
    "so observations with available values may not represent all dams equally. "
    "No missing measurements were imputed; unusually large values may need verification."
)
