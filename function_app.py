import azure.functions as func
import json

app = func.FunctionApp()

@app.route(route="GetWeather", auth_level=func.AuthLevel.ANONYMOUS)
@app.sql_input(arg_name="weatherData",
               command_text="SELECT * FROM dbo.WeatherData ORDER BY dateutc DESC",
               connection_string_setting="SqlConnectionString")
def GetWeather(req: func.HttpRequest, weatherData: func.SqlRowList) -> func.HttpResponse:
    # Convert SQL rows to a list of dictionaries for JSON output
    rows = [dict(row) for row in weatherData]
    return func.HttpResponse(json.dumps(rows), mimetype="application/json")