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
