# Global Dams Explorer

CMSE 830 — Final Project

An interactive Streamlit application for students, researchers, and water-resource planners to explore dam characteristics, geographic patterns, and reservoir capacity prediction.

[Open the Streamlit app](https://cmse830-jzwnpby6ivbbcsug7rnmgr.streamlit.app/)

## Data and Analysis

The project uses Global Dam Tracker (GDAT v1), containing 35,140 dam records and 59 variables. The original project CSV (`GDAT\_v1\_dams.csv`) is included in this repository. Numeric formatting is corrected during preprocessing.

* Dam height distributions and height–capacity relationships by purpose
* Interactive geographic map and regional comparisons
* Simple and multiple linear regression with an 80/20 training-validation split (`random\_state=42`)
* Prediction error analysis by dam purpose

## Main Results

31,780 dams have coordinates within valid geographic ranges. Hydroelectricity dominates mapped records in Europe (77%), while irrigation dominates in Asia (60.7%).

|Linear regression features|RMSE|R²|
|-|-:|-:|
|Height (baseline)|1.1999|0.2699|
|Height + Purpose|1.1121|0.3729|
|Height + Purpose + Continent|1.0885|0.3991|

All models predict log10 reservoir capacity. Adding purpose and continent improves prediction, but missing data and substantial unexplained variation limit reliability.

## Setup and Reproducibility

```bash
git clone https://github.com/aidanads/CMSE830.git
cd CMSE830
python -m pip install -r requirements.txt
python -m streamlit run global\_dams\_app.py
```

To reproduce the analysis, start Jupyter from the project folder using `python -m notebook`, open `Global\_Dams\_Final\_Analysis.ipynb`, restart the kernel, and run all cells in order. Keep the original CSV unchanged. The final written report provides detailed methods, results, limitations, and references.

## References

* Zhang, A. T., \& Gu, V. X. (2023). Global Dam Tracker. *Scientific Data, 10*, 111. https://doi.org/10.1038/s41597-023-02008-2
* [GDAT v1 dataset and documentation](https://doi.org/10.5281/zenodo.7616852)
* Software: [pandas](https://pandas.pydata.org/docs/), [NumPy](https://numpy.org/doc/), [Matplotlib](https://matplotlib.org/stable/), [seaborn](https://seaborn.pydata.org/), [SciPy](https://docs.scipy.org/doc/scipy/), [Plotly](https://plotly.com/python/), [scikit-learn](https://scikit-learn.org/stable/), [Streamlit](https://docs.streamlit.io/), [Jupyter](https://docs.jupyter.org/), and [Basemap](https://matplotlib.org/basemap/stable/).

## AI-Use Disclosure

ChatGPT assisted with code development, debugging and visualization.

