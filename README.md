# iPhone Remote Keyboard

Eine kostenlose Windows-Anwendung, mit der du Text vom PC auf dein iPhone übertragen und dein iPhone als Live-Tastatur für den PC verwenden kannst.

## Funktionen

- Dunkle Oberfläche mit blauen Akzenten
- Texteingabe und Zeichenzähler
- Windows-Zwischenablage sowie `Strg+C` / `Strg+V`
- Direkter Text-QR-Code (bis 1.800 UTF-8-Bytes)
- Lokale WLAN-Übertragung (bis 100.000 UTF-8-Bytes)
- **Live-Tastatur:** iPhone-Safari sendet getippte Zeichen an Windows; inklusive Enter, Tab und Löschen
- Zufälliges Zugriffstoken für die lokale Verbindung
- Texte werden nicht in der Cloud gespeichert

## Voraussetzungen

- Windows 10 oder Windows 11
- Python 3.10 oder neuer (nur für Start aus dem Quellcode)

## Lokal starten

```powershell
py -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python main_live.py
```

## iPhone als Live-Tastatur verwenden

1. Windows-PC und iPhone mit demselben privaten WLAN verbinden.
2. Programm starten und **Live-Tastatur starten** anklicken.
3. Am PC zuerst in das Programm/Textfeld klicken, in das geschrieben werden soll.
4. Den QR-Code mit der iPhone-Kamera scannen und die Seite in Safari öffnen.
5. In das Textfeld auf der Webseite tippen. Die Eingaben werden an das aktive Windows-Fenster gesendet.
6. Zum Beenden im Windows-Fenster **Verbindung beenden** anklicken.

Die Live-Tastatur sendet Eingaben an das gerade aktive Windows-Fenster. Klicke deshalb vor dem Tippen am PC bewusst in das richtige Ziel-Feld. Die Webseite muss geöffnet bleiben. Wenn das WLAN Gerätekommunikation blockiert (z. B. Gastnetz oder Client-Isolation), funktioniert die Verbindung nicht.

## Text auf das iPhone übertragen

### Direkter QR-Code
1. Text in das große Feld eingeben.
2. Auf **QR-Code anzeigen** klicken.
3. Den QR-Code mit der iPhone-Kamera scannen.

### Lokales WLAN
1. PC und iPhone im selben WLAN verbinden.
2. **Text übertragen (WLAN)** wählen.
3. Den QR-Code mit der iPhone-Kamera scannen.
4. Auf der Webseite **Text kopieren** antippen.

## EXE bauen

```powershell
python -m pip install -r requirements.txt
python -m pip install pyinstaller
pyinstaller --noconfirm --clean --onefile --windowed --name iPhone-Remote-Keyboard main_live.py
```

Die EXE liegt danach unter `dist/iPhone-Remote-Keyboard.exe`.

## GitHub Actions

Unter **Actions → Build Windows EXE → Run workflow** den Build manuell starten. Nach erfolgreichem Lauf das Artifact `iPhone-Remote-Keyboard-Windows` herunterladen.

## Datenschutz und Sicherheit

- Der Server läuft nur während die Verbindung aktiv ist und wird beim Beenden gestoppt.
- Der Zugriff wird mit einem zufälligen Token geschützt.
- Die lokale WLAN-Verbindung verwendet HTTP und ist nicht verschlüsselt. Verwende sie nur in einem vertrauenswürdigen privaten WLAN und teile den QR-Code/Link nicht öffentlich.
- Die Anwendung sendet nur die Zeichen und Tasten, die du bewusst auf der geöffneten iPhone-Seite eingibst. Es gibt keine versteckte Aufzeichnung.
- Die Live-Tastatur ist für Windows gedacht; eine gewöhnliche iPhone-Webseite kann keine systemweite Tastatur für iOS selbst ersetzen.
