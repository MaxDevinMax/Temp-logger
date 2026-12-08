import os
import json
import csv
import io
from datetime import datetime
from zoneinfo import ZoneInfo
import dropbox
from tuya_connector import TuyaOpenAPI

# Konfiguration
ENDPOINT = "https://openapi.tuyaeu.com"  # Zentraleuropa
FILE_PATH = "/thermometer_daten.csv"

# 1. Geräte-Liste aus Secret laden
devices = json.loads(os.environ["TUYA_DEVICES"])

# 2. Mit Tuya verbinden
openapi = TuyaOpenAPI(
    ENDPOINT,
    os.environ["TUYA_CLIENT_ID"],
    os.environ["TUYA_CLIENT_SECRET"]
)
openapi.connect()

# 3. Mit Dropbox verbinden & bestehende CSV laden
dbx = dropbox.Dropbox(
    oauth2_refresh_token=os.environ["DROPBOX_REFRESH_TOKEN"],
    app_key=os.environ["DROPBOX_APP_KEY"],
    app_secret=os.environ["DROPBOX_APP_SECRET"]
)

output = io.StringIO()
writer = csv.writer(output, delimiter=";")

try:
    _, res = dbx.files_download(FILE_PATH)
    existing_content = res.content.decode("utf-8-sig")
    output.write(existing_content)
except dropbox.exceptions.ApiError:
    writer.writerow(["Datum", "Uhrzeit", "Raum", "Temperatur_C", "Luftfeuchtigkeit_Prozent"])

# Zeitstempel für diesen Durchlauf festlegen
now = datetime.now(ZoneInfo("Europe/Berlin"))
datum_str = now.strftime("%d.%m.%Y")
zeit_str = now.strftime("%H:%M:%S")

# 4. Alle Geräte nacheinander abfragen
for raum, device_id in devices.items():
    response = openapi.get(f"/v1.0/iot-03/devices/{device_id}/status")
    status = {item["code"]: item["value"] for item in response.get("result", [])}

    # Werte auslesen (ggf. Faktor /10 anpassen, je nach Sensor)
    temp_raw = status.get("va_temperature") or status.get("temp_current")
    hum_raw = status.get("va_humidity") or status.get("humidity_value")

    temp = temp_raw / 10.0 if temp_raw is not None else ""
    hum = hum_raw / 10.0 if hum_raw is not None and hum_raw > 100 else (hum_raw if hum_raw is not None else "")

    temp_str = str(temp).replace(".", ",")
    hum_str = str(hum).replace(".", ",")

    writer.writerow([datum_str, zeit_str, raum, temp_str, hum_str])
    print(f"Gespeichert ({raum}): {temp_str} °C, {hum_str} %")

# 5. Aktualisierte Datei in Dropbox speichern
dbx.files_upload(
    output.getvalue().encode("utf-8-sig"),
    FILE_PATH,
    mode=dropbox.files.WriteMode.overwrite
)

