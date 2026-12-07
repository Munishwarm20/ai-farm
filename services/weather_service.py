import requests


def get_weather(city, api_key):
    if not api_key:
        raise RuntimeError("Weather is not connected yet. Add WEATHER_API_KEY in .env to enable live forecasts.")
    try:
        response = requests.get(
            "https://api.openweathermap.org/data/2.5/forecast",
            params={"q": city, "appid": api_key, "units": "metric"},
            timeout=8,
        )
    except requests.RequestException as error:
        raise RuntimeError("Weather service could not be reached. Try again later.") from error
    if response.status_code == 404:
        raise ValueError("Location not found. Check the city name and try again.")
    if response.status_code in (401, 403):
        raise RuntimeError("The weather API key was rejected. Check WEATHER_API_KEY in .env.")
    if response.status_code != 200:
        raise RuntimeError("Weather provider returned an error. Try again later.")
    data = response.json()
    entries = data.get("list", [])
    if not entries:
        raise RuntimeError("Weather provider returned no forecast data.")
    current = entries[0]
    next_day = entries[:8]
    rain = sum(float(item.get("rain", {}).get("3h", 0)) for item in next_day)
    temp = float(current["main"]["temp"])
    humidity = int(current["main"]["humidity"])
    alerts = []
    if temp >= 35:
        alerts.append("High heat: check crop water stress and irrigate during cooler hours.")
    if rain >= 15:
        alerts.append("Rain expected: review irrigation plans and field drainage.")
    if not alerts:
        alerts.append("No high-priority farming alert in the next 24 hours.")
    return {
        "city": data.get("city", {}).get("name", city),
        "temperature": round(temp, 1),
        "humidity": humidity,
        "description": current.get("weather", [{}])[0].get("description", "Forecast available").capitalize(),
        "rainfall_24h_mm": round(rain, 1),
        "alerts": alerts,
        "forecast": [
            {
                "time": item["dt_txt"],
                "temperature": round(float(item["main"]["temp"]), 1),
                "rain": round(float(item.get("rain", {}).get("3h", 0)), 1),
            }
            for item in entries[:8]
        ],
    }
