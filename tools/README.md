# Werkzeuge: Prüfung vor jeder Ablage

**Regel (Tony, 4.12.2026):** Bei Änderungen keine Lagen, die das ganze Poster überdecken oder ausschneiden.
An der Quelle ändern oder alten Inhalt wirklich entfernen. Vor jeder Ablage (PDF in Drive, Webseite hier)
Lagen und Objekte zählen, Ladezeiten messen und mit der Vorfassung vergleichen. Steigen die Werte: erst bereinigen.

Hintergrund: v201/v202 entstanden aus Ausschnitten der Vorfassungen. Jeder Ausschnitt enthielt das ganze
Poster und schnitt nur einen Streifen heraus; über mehrere Fassungen multiplizierte sich das
(PDF v202: 11 Mio. Zeichenbefehle statt 97 000, Edge sehr langsam; Webseite v201: Laden ca. 10 s).

- `pdf_flach.py EIN.pdf AUS.pdf`: entschachtelt eine PDF (ein Inhaltsstrom, Unsichtbares weggelassen; Bild, Text, Links gleich).
- `pruefung.py --fassung N --pdf DATEI.pdf --web ORDNER [--speichern]`: misst und vergleicht mit dem letzten gültigen
  Eintrag in `messwerte.json`. Exit 1 = zu schwer, nicht ablegen. Bei bewusstem Anstieg (z. B. neue Erläuterung):
  `--akzeptieren "Grund"`.
- `webzeit.js`: Ladezeiten in Chromium (Computer und Handy), wird von `pruefung.py` aufgerufen.

Grenzen: keine verschachtelten PDF-Formulare; Mehrfachzeichnung (beim Zeichnen ausgeführt / im Inhalt) höchstens 1,5
für PDF und SVG; jeder Messwert höchstens +25 % gegenüber der Vorfassung (Zeiten mit etwas Spielraum für Messrauschen).

Der Bau ruft das automatisch auf: `build.py` entschachtelt die PDF sofort, `wrap_gh.py` prüft vor dem Kopieren
in dieses Repo und bricht bei Anstieg ab.
