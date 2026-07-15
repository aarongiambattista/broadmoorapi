import azure.functions as func
import json

app = func.FunctionApp()

@app.route(route="GetWeather", auth_level=func.AuthLevel.ANONYMOUS)
# We use a WHERE clause to filter based on a parameterized value passed from the request query string
@app.sql_input(arg_name="weatherData",
               command_text="""
                   SELECT * FROM dbo.WeatherData 
                   WHERE dateutc >= DATEADD(HOUR, -@HoursToFetch, GETUTCDATE()) 
                   ORDER BY dateutc DESC
               """,
               command_type="Text",
               parameters="@HoursToFetch={Query.hours}",
               connection_string_setting="SqlConnectionString")
def GetWeather(req: func.HttpRequest, weatherData: func.SqlRowList) -> func.HttpResponse:
    
    # If the user doesn't provide an ?hours= query parameter, we could handle defaults 
    # But with the SQL binding, it's best to always pass it from the UI (e.g., /api/GetWeather?hours=24)
    
    rows = [dict(row) for row in weatherData]
    return func.HttpResponse(json.dumps(rows), mimetype="application/json")

@app.route(route="GetWeatherStats", auth_level=func.AuthLevel.ANONYMOUS)
@app.sql_input(arg_name="stats30d",
               command_text="SELECT MIN(tempf) AS temp_low, MAX(tempf) AS temp_high, MIN(humidity) AS humidity_low, MAX(humidity) AS humidity_high, MIN(windspeedmph) AS wind_low, MAX(windspeedmph) AS wind_high, MIN(baromrelin) AS pressure_low, MAX(baromrelin) AS pressure_high FROM dbo.WeatherData WHERE dateutc >= DATEDIFF_BIG(MILLISECOND, '1970-01-01', DATEADD(DAY, -30, GETUTCDATE()))",
               connection_string_setting="SqlConnectionString")
@app.sql_input(arg_name="statsAllTime",
               command_text="SELECT MIN(tempf) AS temp_low, MAX(tempf) AS temp_high, MIN(humidity) AS humidity_low, MAX(humidity) AS humidity_high, MIN(windspeedmph) AS wind_low, MAX(windspeedmph) AS wind_high, MIN(baromrelin) AS pressure_low, MAX(baromrelin) AS pressure_high FROM dbo.WeatherData",
               connection_string_setting="SqlConnectionString")
def GetWeatherStats(req: func.HttpRequest, stats30d: func.SqlRowList, statsAllTime: func.SqlRowList) -> func.HttpResponse:
    result = {
        "stats30d": dict(list(stats30d)[0]) if stats30d else {},
        "statsAllTime": dict(list(statsAllTime)[0]) if statsAllTime else {}
    }
    return func.HttpResponse(json.dumps(result), mimetype="application/json")
