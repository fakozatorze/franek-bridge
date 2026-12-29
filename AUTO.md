# Franek Bridge 2.0.3 • sesje automatyczne

## Aktualizacja z 2.0.2 lub 2.0.1

Przed aktualizacją zapisz pełną kopię i zachowaj klucz odzyskiwania. Pozostaw ustawienia i pliki bez zmian. Po uruchomieniu sprawdź wersję 2.0.3 w Raport B198 i AUTO w Sterowanie A4. Wyślij diagnostics / check zgodnie z protokołem. Porównaj D4 z wysłanym czasem i sprawdź wynik w C4.

## Przejście z 2.0.0

1. Przed aktualizacją zabezpiecz pełną kopię w Home Assistant i klucz odzyskiwania. Aktualizacja z 2.0.0 odbywa się poza nowym mechanizmem. Użyj istniejącej aplikacji Franek Bridge Release. Nie odinstalowuj jej. Pozostaw profile.json, google.json, vault.json i folder na Dysku bez zmian.
2. Po aktualizacji otwórz konfigurację aplikacji. Wpisz w `automatic_owner` główny adres Google właściciela arkusza sterowania. Zapisz i uruchom aplikację ponownie. Puste pole pozostawia starszy tryb z lokalnym zatwierdzaniem. W AUTO znikają wnioski i kody. Nie musisz podawać hasła do Google.
3. Opcjonalne `all_supported_devices` udostępnia wszystkie wykryte światła, termostaty, przełączniki, rolety i automatyzacje, także dodane później. Domyślnie pozostaje zakres profilu. W trybie rozszerzonym można wykluczyć konkretne identyfikatory przez listę `excluded_entities` w profilu. Nie rozszerzaj zakresu na obwody krytyczne. Wykluczenia dotyczą zwykłego sterowania, nie są izolacją uprawnień administratora.
4. Sprawdź log startu, wersję w Raport B198 i napis AUTO w Sterowanie A4. W panelu otwórz „Obsługa w innych czatach” lub prywatny plik czaty-auto.txt. Zastąp poprzednią instrukcję w ChatGPT. Potrzebny jest czat z prawem zapisu do Arkuszy Google. Zweryfikuj najpierw polecenie diagnostics / check.
5. Awaryjnie utwórz plik STOP obok profile.json. Po sprawdzeniu sytuacji usuń STOP i uruchom aplikację ponownie. Zatrzymanie procesu nie cofa operacji już przyjętych przez HA. Aby wyłączyć AUTO, wyczyść automatic_owner i zrestartuj aplikację.

## Granice zaufania

AUTO przyjmuje polecenia bez dodatkowego zatwierdzania. Wymaga prywatnego arkusza na Moim dysku. Właściciel, konto usługi z prawem edycji i aplikacje piszące w imieniu tych kont mogą wykonywać polecenia administracyjne. Dodatek nie ustala tożsamości rozmówcy ani autora komórki. Chronić trzeba oba konta i klucze. Nie udostępniaj arkusza innym osobom. Indywidualny czytelnik lub komentujący nie blokuje AUTO, ale może widzieć raporty i historię.

Mostek sprawdza aktualne uprawnienia przy odbiorze. Dodatkowy edytor, grupa, domena, dostęp publiczny lub brak wymaganych danych blokują polecenie. Konto usługi używa zakresu drive.metadata.readonly do pobrania metadanych i listy uprawnień. Mostek porównuje treść A2:C2 z ponownym odczytem tekstu źródłowego. Zapis raportu może zmienić wersję pliku i ostatniego autora, dlatego te pola oraz canShare nie decydują o przyjęciu polecenia. Nigdy nie przesyłaj w arkuszu haseł, tokenów ani prywatnych konfiguracji.

## Odmowy AUTO

Sprawdź log aplikacji oraz Sterowanie C4 po udanej synchronizacji. Ten sam odrzucony wiersz nie jest ponawiany przy każdym odczycie. Po usunięciu przyczyny użyj nowego czasu B4.

- OWNER_MISMATCH lub SERVICE_NOT_EDITOR oznacza problem z właścicielem albo edytorem.
- UNTRUSTED_EDITOR lub ACL_PUBLIC_GROUP_OR_DOMAIN oznacza niedozwolone udostępnienie.
- FILE_HTTP_403, ACL_HTTP_403 lub CELLS_HTTP_403 wskazuje etap odmowy dostępu do pliku, uprawnień lub komórek.
- CELLS_LITERAL_TEXT_REQUIRED wymaga trzech pól tekstowych RAW. COMMAND_CHANGED wskazuje zmianę między odczytami.
- UTC_EXPIRED, UTC_FUTURE i UTC_FORMAT dotyczą czasu. REPLAY oznacza czas już obsłużony lub starszy. Przy błędach REPLAY_STATE sprawdź dostęp do danych dodatku. Nie usuwaj historii w celu ponowienia polecenia.

## Protokół

W Sterowanie A2:C2 zapisuj naraz trzy teksty RAW. W A2 użyj ostatniego czasu UTC z B4 (do 60 sekund), w B2 celu, w C2 parametru. Mostek trwale zapamiętuje obsłużony czas przed działaniem i odrzuca stare wpisy, formuły oraz powtórki. Czas nie jest sekretem. Wysyłaj po jednym wpisie i czekaj na ten sam czas w D4 oraz cel w E4. Dwa równoczesne zapisy do tych samych komórek mogą się nadpisać. Przy nieznanym wyniku sprawdź stan i historię przed kolejnym zapisem.

| Cel | Parametr | Efekt |
|---|---|---|
| session | lista par tekstowych JSON | Pojedynczy pakiet od kopii przed do kopii po |
| begin:projekt | pierwsza lista | Kopia przed, rozpoczęcie prac i pierwsze operacje |
| apply:projekt | kolejna lista | Kontynuacja bez nowej kopii |
| end:projekt | ok | Po testach kontrola konfiguracji i kopia po |
| resume_work:projekt | ok | Wznowienie przerwanej sesji po sprawdzeniu stanu, bez powtarzania poleceń |
| jobs | current, queue, list albo numer zadania | Stan, 10 ostatnich wyników lub jeden z 200 wyników |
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

## Diagnostyka i operacje w 2.0.3

- W B2 wpisuj polecenie, w C2 parametr tekstowy. Operacje zmieniające stan administracyjny umieszczaj w jednej sesji begin, apply, end. Poczekaj na wynik każdego zapisu do arkusza przed nadpisaniem wiersza. Kolejka obsługuje do ośmiu oczekujących pakietów, ale arkusz nadal przyjmuje jeden wiersz na raz.
- `jobs` z parametrem `queue` pokazuje zadania przyjęte i w toku. Podaj numer zadania, aby odczytać szczegóły. Raport A207:F207 pokazuje numer zadania, pozycję, liczbę operacji, procent, początek i koniec UTC. To postęp operacji w pakiecie. Nie szacuje prędkości przesyłania kopii. 100% oznacza koniec obsługi pakietu. Sprawdź również stage, verification i outcomes.
- PRZYJĘTO oznacza wpis do kolejki, ZLECONO oznacza wysłanie, WYKONANO oznacza zakończenie wywołania, ZWERYFIKOWANO oznacza pozytywny odczyt kontrolny. Przy NIEPOTWIERDZONE sprawdź stan przed ponowieniem. Po restarcie odczytaj historię, nie powtarzaj automatycznie operacji.
- Wynik end zawiera backup, after, operations, checks i review. Kontrola porównuje ostatni oczekiwany stan plików, reguł, wpisów, aktualizacji i aplikacji z odczytem HA. Pokazuje do 50 rozbieżności i 50 ostatnich numerów pakietów wymagających kontroli. Nie sprawdza fizycznych skutków. Samo odtworzenie sceny, reload domeny i wysyłka powiadomienia wymagają niezależnej kontroli. Przy błędzie kontroli konfiguracji nie ma kopii końcowej. Rozbieżności poszczególnych zasobów są raportowane przy kopii.
- Start i stop wymagają dwóch zgodnych odczytów info. Stan error wymaga sprawdzenia logu. Restart potwierdza stan po odpowiedzi, bez pomiaru czasu życia kontenera. Skrypt jest sprawdzany na podstawie pojedynczego nowego śladu trace/list, trace/get i stanu off. Bez kontekstu w odpowiedzi HA unikaj równoległego uruchamiania tego samego skryptu. Okno obserwacji wynosi około dwóch minut plus czas API.
- Odczyty Google ponawiamy maksymalnie dwukrotnie po timeout, przerwaniu połączenia, HTTP 429 i wybranych 5xx. Nie odtwarzamy zleceń zmieniających system. Po utracie odpowiedzi na zapis sprawdź historię.

### Integracje

`entry_info` z identyfikatorem wpisu zwraca domain, state i revision. Przekaż ten obiekt jako expected. Parametry dla AUTO są tekstem JSON.

- `entry:ID` z `reload` sprawdza loaded i dostępność aktywnych encji, również tych widocznych przed przeładowaniem. Stan unknown także wymaga sprawdzenia.
- `entry:ID` z `{"action":"remove","expected":{...}}` działa bez dopisywania identyfikatora do profilu tylko dla stanów setup_error, migration_error, setup_retry, not_loaded poza chronionymi domenami. Wcześniejsze reguły dla samego remove pozostają w mocy.
- `setup_flow:DOMENA` przyjmuje listę do sześciu słowników kolejnych formularzy HA. Przykład struktury `[{"city":"Test"},{"metric":true}]`. Pola muszą odpowiadać formularzowi danej integracji. `configure_entry:ID` przyjmuje `{"expected":{...},"steps":[...]}` do formularzy opcji. Zweryfikuj wartości w HA. Złożone selektory, logowanie i OAuth pozostają w panelu. Nie przesyłaj danych dostępowych w arkuszu. Niedokończony formularz może wymagać zamknięcia w HA.

### YAML i logi

- `main_info` z nazwą configuration.yaml, scripts.yaml, automations.yaml lub scenes.yaml zwraca liczbę linii i rewizję. `main_yaml:NAZWA` przyjmuje np. `{"revision":"…","key":"input_boolean","value":{"fb_test":{"name":"Test"}}}` dla nowej sekcji configuration.yaml. Pozostałe pliki przyjmują nowy klucz fb_ i obiekt value. W listach id jest automatyczne. Obsługiwane są dokumenty blokowe oraz puste {} i []. Nie zmieniaj istniejących sekcji tym poleceniem. Do edycji reguł używaj inspect i rule. Tekst zastanych dyrektyw !include i !secret pozostaje lokalny. Traktuj nowe reguły jak kod.
- `{"revision":"…","undo":true}` cofa ostatni zgodny zapis tego pliku. Zawsze pobierz świeżą rewizję. Kontrola konfiguracji HA obejmuje wczytywane pliki. Zapis nie uruchamia automatycznie przeładowania. W razie przerwania procesu podczas zapisu sprawdź plik i prywatną rewizję .pending w /data.
- `logs` z `{"source":"core","level":"error","integration":"met","since":"2026-01-01T10:00:00"}`. Źródła core, supervisor lub app:SLUG. Opcjonalne level (warning, error, critical, all), integration, since i until. Czas według zegara logu, bez przeliczania stref. Wiersze bez daty pomijamy przy filtrze czasu. Wynik zawiera ostatnie 40 dopasowań z pierwszych 1 024 000 bajtów. Wysyłamy jedynie czas, kategorię i wybrane słowa diagnostyczne.
