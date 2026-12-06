import os
import csv
import io
from datetime import datetime
from zoneinfo import ZoneInfo
import dropbox
from tuya_connector import TuyaOpenAPI

# Konfiguration
ENDPOINT = "https://tuyaeu.com"  # Zentraleuropa
FILE_PATH = "/thermometer_daten.csv"

# 1. Tuya Daten abrufen
openapi = TuyaOpenAPI(
    ENDPOINT,
    os.environ["TUYA_CLIENT_ID"],
    os.environ["TUYA_CLIENT_SECRET"]
)
openapi.connect()
response = openapi.get(f"/v1.0/iot-03/devices/{os.environ['TUYA_DEVICE_ID']}/status")

status = {item["code"]: item["value"] for item in response.get("result", [])}

# Werte auslesen (ggf. Faktor /10 anpassen, je nach Sensor)
temp_raw = status.get("va_temperature") or status.get("temp_current")
hum_raw = status.get("va_humidity") or status.get("humidity_value")

temp = temp_raw / 10.0 if temp_raw is not None else ""
hum = hum_raw / 10.0 if hum_raw is not None and hum_raw > 100 else (hum_raw if hum_raw is not None else "")

# 2. Mit Dropbox verbinden
dbx = dropbox.Dropbox(
    oauth2_refresh_token=os.environ["DROPBOX_REFRESH_TOKEN"],
    app_key=os.environ["DROPBOX_APP_KEY"],
    app_secret=os.environ["DROPBOX_APP_SECRET"]
)

# Bestehende CSV herunterladen oder neu starten
output = io.StringIO()
writer = csv.writer(output, delimiter=";")

try:
    _, res = dbx.files_download(FILE_PATH)
    existing_content = res.content.decode("utf-8-sig")
    output.write(existing_content)
except dropbox.exceptions.ApiError:
    writer.writerow(["Datum", "Uhrzeit", "Temperatur_C", "Luftfeuchtigkeit_Prozent"])

# Neue Zeile mit deutscher Zeit anhängen (Komma statt Punkt für deutsches Excel)
now = datetime.now(ZoneInfo("Europe/Berlin"))
temp_str = str(temp).replace(".", ",")
hum_str = str(hum).replace(".", ",")

writer.writerow([now.strftime("%d.%m.%Y"), now.strftime("%H:%M:%S"), temp_str, hum_str])

# Datei in Dropbox speichern
dbx.files_upload(
    output.getvalue().encode("utf-8-sig"),
    FILE_PATH,
    mode=dropbox.files.WriteMode.overwrite
)
print(f"Gespeichert: {temp_str} °C, {hum_str} %")
