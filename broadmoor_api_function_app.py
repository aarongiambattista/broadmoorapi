import azure.functions as func
import json
import time

app = func.FunctionApp()

@app.route(route="GetWeather", auth_level=func.AuthLevel.ANONYMOUS)
@app.sql_input(arg_name="weatherData",
               command_text="SELECT * FROM dbo.WeatherData WHERE dateutc >= DATEDIFF_BIG(MILLISECOND, '1970-01-01', DATEADD(DAY, -30, GETUTCDATE())) ORDER BY dateutc DESC",
               connection_string_setting="SqlConnectionString")
def GetWeather(req: func.HttpRequest, weatherData: func.SqlRowList) -> func.HttpResponse:
    # 1. Safely extract the optional 'hours' parameter, defaulting to 24
    hours_str = req.params.get("hours")
    try:
        hours = int(hours_str) if hours_str else 24
    except ValueError:
        hours = 24

    # 2. Calculate the cutoff in milliseconds since Unix Epoch
    cutoff_ms = int(time.time() * 1000) - (hours * 3600 * 1000)
    
    # 3. Filter rows locally
    rows = []
    for row in weatherData:
        row_dict = dict(row)
        if row_dict.get('dateutc', 0) >= cutoff_ms:
            rows.append(row_dict)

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
