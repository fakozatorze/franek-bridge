# Franek Bridge 2.0.1 • sesje automatyczne

## Przejście z 2.0.0

1. Przed aktualizacją zabezpiecz pełną kopię w Home Assistant i klucz odzyskiwania. Aktualizacja z 2.0.0 odbywa się poza nowym mechanizmem. Użyj istniejącej aplikacji Franek Bridge Release. Nie odinstalowuj jej. Pozostaw profile.json, google.json, vault.json i folder na Dysku bez zmian.
2. Po aktualizacji otwórz konfigurację aplikacji. Wpisz w `automatic_owner` główny adres Google właściciela arkusza sterowania. Zapisz i uruchom aplikację ponownie. Puste pole pozostawia starszy tryb z lokalnym zatwierdzaniem. W AUTO znikają wnioski i kody. Nie musisz podawać hasła do Google.
3. Opcjonalne `all_supported_devices` udostępnia wszystkie wykryte światła, termostaty, przełączniki, rolety i automatyzacje, także dodane później. Domyślnie pozostaje zakres profilu. W trybie rozszerzonym można wykluczyć konkretne identyfikatory przez listę `excluded_entities` w profilu. Nie rozszerzaj zakresu na obwody krytyczne. Wykluczenia dotyczą zwykłego sterowania, nie są izolacją uprawnień administratora.
4. Sprawdź log startu, wersję w Raport B198 i napis AUTO w Sterowanie A4. W panelu otwórz „Obsługa w innych czatach” lub prywatny plik czaty-auto.txt. Zastąp poprzednią instrukcję w ChatGPT. Potrzebny jest czat z prawem zapisu do Arkuszy Google. Zweryfikuj najpierw polecenie diagnostics / check.
5. Awaryjnie utwórz plik STOP obok profile.json. Po sprawdzeniu sytuacji usuń STOP i uruchom aplikację ponownie. Zatrzymanie procesu nie cofa operacji już przyjętych przez HA. Aby wyłączyć AUTO, wyczyść automatic_owner i zrestartuj aplikację.

## Granice zaufania

Konto Google właściciela i każda aplikacja mogąca pisać w jego imieniu uzyskują możliwość wykonywania poleceń administracyjnych. Utrata konta może oznaczać utratę kontroli nad HA. Dodatek nie ustala tożsamości rozmówcy ChatGPT. Wymaga prywatnego arkusza w Moim dysku z dokładnie dwoma uprawnieniami użytkowników (właściciel i konto usługi jako edytor). Konto usługi musi widzieć pełną listę uprawnień. Dodatkowy zakres drive.metadata.readonly umożliwia mu odczyt metadanych dostępnych plików. Nie udostępniaj mu innych plików.

Przy poleceniu mostek sprawdza uprawnienia, ostatnią osobę modyfikującą plik i wersję pliku po obu stronach odczytu surowych komórek. Google podaje ostatniego autora całego pliku. Zmiana równoległa, opóźnienie metadanych lub brak dostępu może spowodować odmowę. Nigdy nie przesyłaj w arkuszu haseł, tokenów ani prywatnych konfiguracji. Traktuj reguły HA i instalowane aplikacje jak kod. Rozważ ryzyko przed włączeniem AUTO.

## Protokół

W Sterowanie A2:C2 zapisuj naraz trzy teksty RAW. W A2 użyj ostatniego czasu UTC z B4 (do 60 sekund), w B2 celu, w C2 parametru. Mostek trwale zapamiętuje obsłużony czas przed działaniem i odrzuca stare wpisy, formuły oraz powtórki. Czas nie jest sekretem. Wysyłaj po jednym wpisie i czekaj na ten sam czas w D4 oraz cel w E4. Dwa równoczesne zapisy do tych samych komórek mogą się nadpisać. Przy nieznanym wyniku sprawdź stan i historię przed kolejnym zapisem.

| Cel | Parametr | Efekt |
|---|---|---|
| session | lista par tekstowych JSON | Pojedynczy pakiet od kopii przed do kopii po |
| begin:projekt | pierwsza lista | Kopia przed, rozpoczęcie prac i pierwsze operacje |
| apply:projekt | kolejna lista | Kontynuacja bez nowej kopii |
| end:projekt | ok | Po testach kontrola konfiguracji i kopia po |
| resume_work:projekt | ok | Wznowienie przerwanej sesji po sprawdzeniu stanu, bez powtarzania poleceń |
| jobs | current, list albo numer zadania | Stan, 10 ostatnich wyników lub jeden ze 100 wyników |
| store | list, numer strony od 0 albo identyfikator aplikacji | Katalog Supervisora po 80 pozycji |
| yaml | list lub nazwa pliku | Lista albo rewizja, liczba linii i typ danych bez treści |

Nazwa projektu zawiera 1–36 małych liter ASCII, cyfr, łączników lub podkreśleń. Pakiet zawiera 1–20 par, np. `[["reload","script"],["reload","automation"]]`. Limit parametru to 40 000 znaków. Polecenia administracyjne wysłane oddzielnie poza sesją tworzą własny pakiet. Podczas otwartych prac używaj apply. Słowo confirm występujące w starszych parametrach jest stałą protokołu, bez interakcji w panelu. Osobne polecenie backup w AUTO jest wyłączone.

Kolejka przyjmuje do ośmiu oczekujących pakietów, czas oczekiwania do godziny. Po błędzie pozostałe oczekujące pakiety są odrzucane. Raport A203:D203 pokazuje numer zadania, etap, liczbę obsłużonych operacji i identyfikator pierwszej kopii. A204:D204 pokazuje otwartą sesję, długość kolejki, ostatnią kopię końcową i tryb. C4 z numerem kolejki oznacza tylko przyjęcie. Sprawdź wyniki operacji w jobs. ZLECONO oznacza, że trzeba dodatkowo sprawdzić skutek.

## Kopie i przerwanie

Przed pierwszą zmianą wymagana jest pełna zaszyfrowana kopia i weryfikacja przesłanego pliku na Dysku. Po zakończeniu prac dodatek sprawdza konfigurację i dostępność HA oraz tworzy drugą kopię. Bez harmonogramu i bez kopii przy codziennym sterowaniu. Pozostają trzy najnowsze zweryfikowane archiwa mostka. Potrzebne jest miejsce na chwilową czwartą kopię. Właściciel kontroluje lokalne archiwa, wolne miejsce i samodzielnie przywraca system. Nie ma automatycznego odtwarzania.

Błąd po rozpoczęciu prac pozostawia sesję przerwaną. Po restarcie nie odtwarzamy kolejki. Sprawdź jobs/current i stan systemu, następnie użyj resume_work i apply lub end. Dotyczy to również restartu hosta, Core i aktualizacji samego mostka. W razie błędu wysyłania sprawdź, czy archiwum trafiło na Dysk. Ponowne zamknięcie może utworzyć kolejny plik. Przerwa w rozmowie nie kończy sesji.

## Pozostałe rozszerzenia

- Automatyzacje z steps obsługują mode, offset w minutach dla słońca i motion_seconds dla stanu ruchu. Kroki obsługują też dozwolone przełączniki, rolety i parametry świateł. Do edycji istniejących reguł służą inspect i rule z rewizją.
- W sesji patch_yaml:plik.yaml przyjmuje tekst JSON z revision i content. Edycja ogranicza się do folderu franek. Po błędzie kontroli konfiguracji następuje próba cofnięcia własnego zapisu. Kontrola HA obejmuje tylko włączone pliki.
- Usuwanie wpisów integracji nadal respektuje removable_entries. W AUTO można lokalnie ustawić allow_failed_entries na true dla niedziałających wpisów z domen wskazanych w integrations. Po usunięciu następuje ponowny odczyt wpisów.
- Aktualizacja przez update:update.ENCJA oczekuje na zainstalowaną wersję po przekroczeniu czasu. Aplikacje są sprawdzane przed instalacją oraz po wykonaniu operacji. Po restarcie aplikacji sprawdzany jest stan uruchomienia. Niespójność opcji powoduje próbę cofnięcia przy stabilnym odczycie.
- Pełny wykaz poleceń bazowych jest w [dokumentacji](franek_bridge_release/DOCS.md). Zasady AUTO powyżej mają pierwszeństwo.
