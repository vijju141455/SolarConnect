# SolarConnect - Solar Radiation Data Visualisation
# Run: python solarconnect_visualisation.py
# Install required packages once:
# pip install pandas matplotlib

import pandas as pd
import matplotlib.pyplot as plt

# Keep this Python file in the same folder as the cleaned CSV.
df = pd.read_csv("SolarConnect_Solar_Radiation_Analysed.csv")
df["datetime"] = pd.to_datetime(df["datetime"], errors="coerce")
df = df.dropna(subset=["datetime", "solar_radiation_w_m2"])

# 1. Daily average solar radiation for each station
df["date"] = df["datetime"].dt.date
daily = df.groupby(["date", "Station"])["solar_radiation_w_m2"].mean().reset_index()

plt.figure(figsize=(12, 5))
for station, group in daily.groupby("Station"):
    plt.plot(pd.to_datetime(group["date"]), group["solar_radiation_w_m2"], label=station)
plt.title("Daily Average Solar Radiation by Station")
plt.xlabel("Date")
plt.ylabel("Average Solar Radiation (W/m2)")
plt.legend()
plt.xticks(rotation=30)
plt.tight_layout()
plt.show()

# 2. Monthly average solar radiation for each station
df["month"] = df["datetime"].dt.to_period("M").astype(str)
monthly = df.groupby(["month", "Station"])["solar_radiation_w_m2"].mean().reset_index()

plt.figure(figsize=(12, 5))
for station, group in monthly.groupby("Station"):
    plt.plot(group["month"], group["solar_radiation_w_m2"], marker="o", label=station)
plt.title("Monthly Average Solar Radiation by Station")
plt.xlabel("Month")
plt.ylabel("Average Solar Radiation (W/m2)")
plt.legend()
plt.xticks(rotation=30)
plt.tight_layout()
plt.show()

# 3. Compare the overall average for both stations
station_average = df.groupby("Station")["solar_radiation_w_m2"].mean()
station_average.plot(kind="bar", figsize=(8, 5), title="Overall Average Solar Radiation by Station")
plt.xlabel("Station")
plt.ylabel("Average Solar Radiation (W/m2)")
plt.tight_layout()
plt.show()
