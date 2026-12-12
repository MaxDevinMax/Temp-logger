import os
import json
import csv
import io
import math
from datetime import datetime
from zoneinfo import ZoneInfo
import dropbox
from tuya_connector import TuyaOpenAPI

# Konfiguration
ENDPOINT = "https://openapi.tuyaeu.com"  # Zentraleuropa
FILE_PATH = "/thermometer_daten.csv"

# Kalibrierungs-Offsets: (Temperatur_Offset, Luftfeuchtigkeit_Offset)
# Gemittelt aus beiden Messreihen (Referenz: 21,5 °C Glasthermometer & ~43,1 % Sensor-Mittelwert)
OFFSETS = {
    "Flur OG": (0.5, 1.07),
    "HWR": (0.5, 1.07),
    "Werkstatt": (1.0, 1.07),
    "Gartenhütte": (0.5, 0.07),
    "Büro": (0.5, -0.43),
    "Großes Gästezimmer": (0.5, 0.07),
    "Kinder WC": (0.5, -0.43),
    "Somar": (0.5, -1.93),
    "Mona Büro": (1.0, 1.07),
    "Gästezimmer": (0.5, -0.93),
    "Schlafzimmer": (1.0, -0.43),
    "WC": (0.5, -0.93),
    "Bad": (0.5, 1.07),
    "Garage": (0.5, 0.07),
    "Wohnzimmer": (0.5, -0.43)
}

def berechne_wassergehalt(temp_c, rel_hum):
    if temp_c == "" or rel_hum == "":
        return ""
    # Magnus-Formel zur Berechnung der absoluten Luftfeuchtigkeit in g/m³
    saettigungsdampfdruck = 6.112 * math.exp((17.62 * temp_c) / (243.12 + temp_c))
    dampfdruck = (rel_hum / 100.0) * saettigungsdampfdruck
    abs_feuchte = (216.7 * dampfdruck) / (temp_c + 273.15)
    return round(abs_feuchte, 1)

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
    try:
        existing_content = res.content.decode("utf-8-sig")
    except UnicodeDecodeError:
        existing_content = res.content.decode("cp1252")
    output.write(existing_content)
except dropbox.exceptions.ApiError:
    writer.writerow([
        "Datum",
        "Uhrzeit",
        "Raum",
        "Temperatur_C",
        "Luftfeuchtigkeit_Prozent",
        "Wassergehalt_g_m3"
    ])
# Zeitstempel für diesen Durchlauf festlegen
now = datetime.now(ZoneInfo("Europe/Berlin"))
datum_str = now.strftime("%d.%m.%Y")
zeit_str = now.strftime("%H:%M:%S")

# 4. Alle Geräte nacheinander abfragen
for raum, device_id in devices.items():
    response = openapi.get(f"/v1.0/iot-03/devices/{device_id}/status")
    status = {item["code"]: item["value"] for item in response.get("result", [])}

    # Werte sicher auslesen (funktioniert auch exakt bei 0 °C)
    temp_raw = status.get("va_temperature")
    if temp_raw is None:
        temp_raw = status.get("temp_current")

    hum_raw = status.get("va_humidity")
    if hum_raw is None:
        hum_raw = status.get("humidity_value")

    temp = temp_raw if temp_raw is not None else ""
    hum = hum_raw / 10.0 if hum_raw is not None and hum_raw > 100 else (hum_raw if hum_raw is not None else "")

 # Kalibrierungs-Offsets anwenden
    temp_offset, hum_offset = OFFSETS.get(raum.strip(), (0.0, 0.0))
    if temp != "":
        temp = round(temp + temp_offset, 1)
    if hum != "":
        hum = round(hum + hum_offset, 1)
    
    wassergehalt = berechne_wassergehalt(temp, hum)

    temp_str = str(temp).replace(".", ",")
    hum_str = str(hum).replace(".", ",")
    wasser_str = str(wassergehalt).replace(".", ",")

    writer.writerow([datum_str, zeit_str, raum, temp_str, hum_str, wasser_str])
    print(f"Gespeichert ({raum}): {temp_str} °C, {hum_str} %, {wasser_str} g/m³")

# 5. Aktualisierte Datei in Dropbox speichern
dbx.files_upload(
    output.getvalue().encode("utf-8-sig"),
    FILE_PATH,
    mode=dropbox.files.WriteMode.overwrite
)


