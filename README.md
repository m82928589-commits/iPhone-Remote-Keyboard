# iPhone Remote Keyboard

Eine kostenlose Windows-11-Anwendung, mit der du Text vom PC auf dein iPhone übertragen kannst. Die App steuert **nicht** direkt die iPhone-Tastatur. Stattdessen nutzt sie QR-Codes oder eine temporäre lokale WLAN-Webseite.

## Funktionen

- Dunkle Oberfläche mit blauen Akzenten
- Texteingabe und Zeichenzähler
- Windows-Zwischenablage sowie `Strg+C` / `Strg+V`
- Direkter Text-QR-Code (bis 1.800 UTF-8-Bytes)
- Lokale WLAN-Übertragung (bis 100.000 UTF-8-Bytes)
- WLAN-Server mit zufälligem Zugriffstoken; Text bleibt im Arbeitsspeicher
- Kein Konto, kein Cloud-Dienst und keine Speicherung der Texte

## Voraussetzungen

- Windows 11
- Python 3.10 oder neuer (nur für Start aus dem Quellcode)

## Lokal starten

```powershell
py -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python main.py
```

## Auf das iPhone übertragen

### Direkter QR-Code
1. Text in das große Feld eingeben.
2. Auf **QR-Code anzeigen** klicken.
3. Den QR-Code mit der iPhone-Kamera scannen.
4. Den erkannten Text auf dem iPhone kopieren.

Diese Methode eignet sich für kurze Texte. QR-Codes haben eine begrenzte Kapazität.

### Lokales WLAN
1. PC und iPhone mit demselben WLAN verbinden.
2. Text eingeben und **Text übertragen (WLAN)** wählen.
3. Falls Windows nachfragt, den Zugriff im privaten Netzwerk erlauben.
4. Den QR-Code mit der iPhone-Kamera scannen.
5. Auf der geöffneten Webseite **Text kopieren** antippen.

Die Webseite wird nur vom PC im lokalen Netzwerk bereitgestellt. Der Link enthält ein zufälliges Zugriffstoken. Beim Schließen der App wird der Server beendet. Nutze diese Funktion nur in einem vertrauenswürdigen privaten WLAN. Das WLAN muss Gerätekommunikation erlauben; Gastnetzwerke oder Client-Isolation können sie blockieren.

## EXE selbst bauen

```powershell
python -m pip install -r requirements.txt
python -m pip install pyinstaller
pyinstaller --noconfirm --clean --onefile --windowed --name iPhone-Remote-Keyboard main.py
```

Die EXE liegt danach unter `dist/iPhone-Remote-Keyboard.exe`.

## GitHub Actions

Der Workflow `.github/workflows/build.yml` startet bei veröffentlichten Releases und zusätzlich manuell über **Actions → Build Windows EXE → Run workflow**. Er baut eine Windows-EXE, lädt sie als Actions-Artifact hoch und hängt sie bei einem Release als Datei an.

Für einen Release:
1. Repository auf GitHub erstellen und Projektdateien hochladen.
2. Unter **Releases → Draft a new release** ein Tag wie `v1.0.0` erstellen.
3. Release veröffentlichen und den Build im Actions-Tab verfolgen.

## Datenschutz und Grenzen

- Kein Upload zu fremden Servern.
- Keine dauerhafte Speicherung eingegebener Texte durch die App.
- Die WLAN-Übertragung ist unverschlüsselt (HTTP) und nur für vertrauenswürdige lokale Netzwerke gedacht. Teile den Link nicht öffentlich.
- iOS erlaubt einer gewöhnlichen Windows-Anwendung keine beliebigen direkten Tastatureingaben über USB/Bluetooth. Deshalb bietet dieses Projekt eine realistische Kopierlösung statt einer vorgetäuschten Fernsteuerung.
