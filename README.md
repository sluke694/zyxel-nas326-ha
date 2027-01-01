# Zyxel NAS326 für Home Assistant

Liest RAID-Status, Speicherplatz, SMART-Werte und Temperaturen der Zyxel NAS326 per SSH im Heimnetz aus. Die Integration liest nur. Auf der NAS wird nichts installiert, abgelegt oder verändert.

Inoffizielles Projekt, kein Produkt von Zyxel. Nutzung auf eigene Gefahr. Die Integration ersetzt kein Backup.

## Voraussetzungen

- Zyxel NAS326 mit eingeschaltetem SSH (Weboberfläche der NAS, Systemsteuerung → Terminal)
- Benutzer `root` mit dem Admin-Passwort der NAS. Als `admin` sind keine SMART-Werte lesbar.
- Home Assistant 2026.10 oder neuer

**Teststand:** Läuft an einer NAS326 mit zwei Platten im RAID 1. Fehlerfälle wie Plattenausfall sind nur gegen eine simulierte NAS getestet.

## Installation

1. Einstellungen → **Marketplace** → **Über Link hinzufügen**, `https://github.com/sluke694/zyxel-nas326-ha` eintragen und hinzufügen. (Vor Home Assistant 2026.11: HACS → ⋮ → Benutzerdefinierte Repositories, Typ Integration.)
2. „Zyxel NAS326“ herunterladen und Home Assistant neu starten.
3. Einstellungen → Geräte & Dienste → Integration hinzufügen → **Zyxel NAS326**.
4. IP-Adresse, Port, Benutzer und Passwort eingeben.

Der Weg über den Link setzt ein öffentliches Repository voraus. Von Hand: Ordner `custom_components/zyxel_nas326` nach `/config/custom_components/` kopieren und neu starten.

## Einstellungen

- **IP-Adresse, Port, Benutzer, Passwort:** Integration öffnen → ⋮ am Eintrag → Neu konfigurieren. Das Passwort muss dabei neu eingegeben werden.
- **Abfrageintervall:** über das Zahnrad der Integration, 5 bis 1440 Minuten, Standard 15.

## Entitäten

| Entität | Bedeutung |
|---|---|
| RAID-Status | OK, Platte ausgefallen, wird wiederhergestellt |
| RAID (Problem) | an, sobald das RAID nicht vollständig ist |
| Speicher belegt, frei, Auslastung | Datenvolume |
| RAM-Auslastung, CPU-Last, Chiptemperatur | |
| Letzter Neustart | |
| Letzte Abfrage | letzte erfolgreiche Abfrage, bleibt bei einem Ausfall stehen |
| Je Platte: SMART (Problem) | an, wenn SMART nicht „PASSED“ meldet |
| Je Platte: aktiv | aus im Standby |
| Je Platte: Temperatur, Betriebsstunden, CRC-Fehler | |
| Je Platte: defekte, schwebende, unkorrigierbare Sektoren | sollten 0 sein |

## Gut zu wissen

- **Standby:** Die SMART-Abfrage weckt schlafende Platten nicht. Home Assistant zeigt dann die letzten Werte, auch nach einem Neustart. Ausnahme: Gibt es von einer Platte noch gar keine Werte, wird sie einmal geweckt. Ob der SSH-Login selbst sie weckt, ist nicht geprüft.
- **Lüfterdrehzahl:** Es wurde kein auslesbarer Sensor gefunden.
- **Passwort:** Es liegt unverschlüsselt in der Konfiguration von Home Assistant und damit auch in dessen Backups.
- **SSH-Schlüssel:** Der Schlüssel der NAS wird beim Einrichten gespeichert. Ändert er sich, wird kein Passwort gesendet, bis du dich neu anmeldest.
- SSH nur im Heimnetz nutzen, keine Portfreigabe einrichten. Zyxel hat den Sicherheitssupport der NAS326 Ende 2023 beendet.

## Änderungen

Siehe [CHANGELOG.md](CHANGELOG.md).
