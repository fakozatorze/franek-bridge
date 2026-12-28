# Uruchomienie

Dodatek wymaga dostępu do Google Sheets API, własnego arkusza i konta usługi. Nie generuje arkusza. Karty wymagane w arkuszu to Sterowanie (10 wierszy), Encje (3000) i Raport (210), każda z co najmniej 7 kolumnami.

1. Zainstaluj aplikację. W jej folderze w app_configs umieść google.json z kluczem konta usługi i profile.json kodowany w UTF-8. Profil zawiera sheet (identyfikator arkusza) i trzy listy identyfikatorów encji z prefiksem domeny. Pola lights, climate i automation wymagają odpowiednio 5, 3 i 3 różnych wpisów. Nie dodawaj alarmu ani urządzeń zabezpieczających.
2. Przed przejściem wyłącz Watchdog i start z systemem starej aplikacji oraz zatrzymaj ją. Zrób kopię HA. Zachowaj starszą aplikację. Dane wewnętrzne /data z poprzedniej aplikacji nie przechodzą automatycznie. Wcześniejsze reguły HA pozostają w HA, bez przypisania do nowej instancji.
3. Uruchom nową wersję i sprawdź wersję oraz czas UTC w Raport B198:B199. Włącz start z systemem. Jeżeli nie widzisz raportu, sprawdź log aplikacji. Aby wrócić, zatrzymaj nową aplikację, wyłącz jej autostart i uruchom starą. Wycofanie mostka nie cofa zmian w HA.

## Protokół

W Sterowanie A2:C2 zapisuj jednocześnie trzy ciągi tekstowe. A2 to aktualny kod A4 (120 s), B2 to cel, C2 to parametr. Wynik C4 dotyczy kodu D4. Sprawdź również świeżość B4. Nie ponawiaj w ciemno poleceń, których wynik jest nieznany. Stany świateł są w A6:B10. Encje zawierają wybrane stany, nazwy, nastawy i czasy UTC, także dane ruchu. Arkusz nie przechowuje pełnego logu.

- diagnostics / check zwraca wersję oraz dostępność danych. logs / summary i history / identyfikator encji zapisują podsumowanie i maksymalnie 99 ostatnich zmian z 24 godzin w karcie Raport.
- Wpisz jako cel identyfikator dozwolonej encji. Parametr to on lub off dla światła lub automatyzacji. Dla termostatu w trybie heat użyj 16–24 stopni C w granicach urządzenia.
- Reguły korzystają z identyfikatorów fb_ i małych liter ASCII. Przykład podglądu to preview:automation:fb_demo z parametrem {"at":"18:00","steps":[["light.example","on"],["wait",30],["light.example","off"]]}. Zastąp light.example wpisem z listy lokalnej. Dostępne wyzwalacze to at, sun (sunrise lub sunset) albo motion (czujnik ruchu lub obecności). Opcjonalne days to lista skrótów mon–sun, dark to true. Sekwencja obejmuje maksymalnie 15 kroków i łącznie 3 godziny oczekiwania. Skrypt przyjmuje samo steps. Scena przyjmuje np. {"lights":{"light.example":"off"}}.
- Zamiast preview użyj create lub edit, aby zapisać. check i undo przyjmują parametr confirm. run uruchamia własny skrypt lub scenę. enable i disable dotyczą własnej automatyzacji. Cofnięcie edycji wymaga zgodności bieżącej konfiguracji z ostatnim zapisem. Nie usuwa nowo utworzonej reguły. Interfejsy konfiguracyjne zależą od wersji Core. Przy błędzie zapisu sprawdź konfigurację w HA przed ponowną próbą.
- bridge_update / numer wersji z Raport D206 zleca update.install z kopią, o ile istnieje jednoznaczna obsługiwana encja mostka i HA wykrył aktualizację. Stan po restarcie odczytaj w Raport A210:E210 i B198:B199. Automatyczne aktualizacje w samym HA działają niezależnie od tego polecenia. Nie gwarantują wykonania kopii przez mostek. Do aktualizacji używaj tylko zaufanego repozytorium. Mostek sam nie weryfikuje podpisów i nie uruchamia kodu przesłanego przez arkusz.

## Diagnostyka aktualizacji 1.2.1

Raport A213:E300 wymaga 300 wierszy. Pokazuje łączną liczbę encji update z API stanów oraz pierwsze 86 identyfikatorów, stanów, wersji i masek obsługiwanych funkcji. Pełna lista nazw i identyfikatorów trafia do karty Encje. Wyłączone encje mogą nie pojawić się w API. BRAK w A206 oznacza brak dopasowania identyfikatora, WIELE oznacza niejednoznaczność. W obu przypadkach mostek odmawia instalacji. Wykrycie innych aktualizacji nie daje możliwości ich instalowania.
