import requests
import pandas as pd

# Bengaluru location
latitude = 12.9716
longitude = 77.5946

# NASA POWER API
url = "https://power.larc.nasa.gov/api/temporal/daily/point"

params = {
    "parameters": "ALLSKY_SFC_SW_DWN",
    "community": "RE",
    "latitude": latitude,
    "longitude": longitude,
    "start": "20210101",
    "end": "20251231",
    "format": "JSON",
    "time-standard": "UTC"
}

print("Connecting to NASA POWER...")

response = requests.get(url, params=params, timeout=60)
response.raise_for_status()

data = response.json()

# Extract solar radiation data
solar_data = data["properties"]["parameter"]["ALLSKY_SFC_SW_DWN"]

# Convert into a DataFrame
df = pd.DataFrame(
    list(solar_data.items()),
    columns=["Date", "Solar_Radiation_kWh_m2_day"]
)

# Format dates
df["Date"] = pd.to_datetime(df["Date"], format="%Y%m%d")

# Remove missing values
df = df[df["Solar_Radiation_kWh_m2_day"] != -999]

# Save CSV
df.to_csv("Bengaluru_NASA_Solar_Data.csv", index=False)

print("\nNASA POWER data downloaded successfully!")
print(df.head())
print("\nTotal records:", len(df))
print("First date:", df["Date"].min())
print("Last date:", df["Date"].max())
print("\nFile saved as Bengaluru_NASA_Solar_Data.csv")