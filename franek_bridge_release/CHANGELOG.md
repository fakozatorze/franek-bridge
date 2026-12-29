## 2.0.3

- Kontrola stanu aplikacji, wykonania skryptów i przeładowania integracji.
- Kolejka z historią przerwań, postępem i kontrolą zasobów przed kopią końcową.
- Obsługa prostych formularzy, rewizji YAML, filtrowanych logów i ponowień odczytów Google.
- Zachowaj istniejący profil i ustawienia AUTO. Szczegóły w AUTO.md.

## 2.0.2

- AUTO sprawdza listę uprawnień Drive i treść polecenia niezależnie od zapisu raportów.
- Dozwoleni są indywidualni czytelnicy i komentujący. Prawo zapisu mają wyłącznie właściciel i konto usługi.
- Szczegółowa przyczyna odmowy w logu i Sterowanie C4. Brak cyklicznych prób wykonania niezmienionego odrzuconego wiersza.
- Przed aktualizacją przeczytaj AUTO.md i wykonaj kopię.

## 2.0.1

- Opcjonalne sesje AUTO z prywatnego arkusza, bez zatwierdzania w panelu. Sprawdź AUTO.md przed aktywacją.
- Dwie pełne kopie Drive na zakończoną sesję AUTO. Osobna kolejka, historia, obsługa przerw i alarmy.
- Weryfikacja wersji po timeout, katalog i zgodność aplikacji, kontrole wpisów integracji, rozszerzenie automatyzacji i rewizje YAML.

# 2.0.0

- Zachowanie istniejącego profilu 1.2.1 oraz prywatna instrukcja dla kolejnych rozmów.
- Sterowanie grupowe z kontrolą stanów, harmonogramy, diagnostyka i tryb serwisowy.
- Zatwierdzanie sesji w panelu Ingress, szyfrowane kopie na Dysku i retencja trzech kopii.
- Edycja reguł i kart, operacje administracyjne oraz nadzór nad procesem.
- Wymagana ręczna aktualizacja. Sprawdź uprawnienia oraz zachowaj kopię przed migracją.

# 1.2.1

Diagnostyka aktualizacji rozróżnia brak pasującej encji i wiele dopasowań. Raport zawiera liczbę i listę widocznych encji aktualizacji. Bez rozszerzenia uprawnień sterowania.

# 1.2.0

Pierwsze wydanie repozytoryjne. Osobny profil lokalny, podgląd reguł, włączanie i wyłączanie własnych automatyzacji, skrypty i sceny, raport po restarcie oraz aktualizacje przez Home Assistant. Migracja z aplikacji lokalnej wymaga jednorazowej konfiguracji.
