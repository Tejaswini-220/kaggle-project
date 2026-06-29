import logging
from mcp.server.fastmcp import FastMCP

# Initialize FastMCP server
mcp = FastMCP("EcoHealthServer")
logger = logging.getLogger("mcp_server")

@mcp.tool()
def get_air_quality(location: str) -> str:
    """Gets the Air Quality Index (AQI) and main pollutant details for a location.

    Args:
        location: The name of the city or region to retrieve AQI for.
    """
    loc = location.lower()
    if "san francisco" in loc or "sf" in loc:
        return "Air Quality: Moderate (AQI: 55). Main pollutant: PM2.5. Allergy warning: Pollen levels are moderate."
    elif "new york" in loc or "ny" in loc:
        return "Air Quality: Poor (AQI: 120). Main pollutant: Ozone. Alert: High allergen counts (oak pollen)."
    elif "london" in loc:
        return "Air Quality: Good (AQI: 35). Main pollutant: NO2. Pollen level: Low."
    else:
        return f"Air Quality for {location}: Moderate (AQI: 65). Pollen level: High (grass pollen)."

@mcp.tool()
def get_weather_alerts(location: str) -> str:
    """Checks for active weather or environmental health alerts in a location.

    Args:
        location: The name of the city or region to check for weather alerts.
    """
    loc = location.lower()
    if "san francisco" in loc or "sf" in loc:
        return "Weather Alert: Dense Fog Advisory until 10:00 AM."
    elif "new york" in loc or "ny" in loc:
        return "Weather Alert: Extreme Heat Warning. Temperatures expected to reach 98°F."
    else:
        return f"Weather for {location}: No active weather alerts."

@mcp.tool()
def check_pollen_counts(location: str) -> str:
    """Gets the allergen/pollen count (grass, tree, weed) for a location.

    Args:
        location: The name of the city or region to check pollen levels for.
    """
    loc = location.lower()
    if "san francisco" in loc or "sf" in loc:
        return "Tree Pollen: Moderate. Grass Pollen: Low. Weed Pollen: Low."
    elif "new york" in loc or "ny" in loc:
        return "Tree Pollen: High (Oak). Grass Pollen: Moderate. Weed Pollen: Low."
    else:
        return f"Pollen report for {location}: Tree Pollen: Low. Grass Pollen: High. Weed Pollen: Low."

if __name__ == "__main__":
    mcp.run()
