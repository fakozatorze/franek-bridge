# Franek Bridge 2.0.3
W trybie AUTO obowiązują rozszerzenia opisane w [AUTO.md](../AUTO.md), w tym nowe reguły integracji i plików głównych.

[Konfiguracja AUTO, aktualizacja z 2.0.0 i sesje z dwiema kopiami](https://github.com/fakozatorze/franek-bridge/blob/main/AUTO.md)

Tryb AUTO włącza się przez automatic_owner w konfiguracji aplikacji. Puste pole zachowuje działanie 2.0.0. Po włączeniu AUTO użyj nowych instrukcji czatu. Ustawienia prywatne pozostają lokalne.

## Dokumentacja trybu zgodności 2.0.0


Przed aktualizacją z 1.2.1 wykonaj i pobierz pełną kopię HA oraz zachowaj klucz odzyskiwania poza HA. Użyj aktualizacji istniejącej aplikacji. [Pełna instrukcja instalacji](https://github.com/fakozatorze/franek-bridge/blob/main/INSTALL.md).

Przykład struktury prywatnego profilu dla nowej instalacji. Zachowaj istniejący profil przy aktualizacji.

```json
{"sheet":"IDENTYFIKATOR_PRYWATNEGO_ARKUSZA","lights":["light.example"],"climate":["climate.example"],"automation":["automation.example"],"watch":["light.example"]}
```

## Dostęp z innych czatów

Rozwiń w panelu pozycję Obsługa w innych czatach i dodaj wygenerowany tekst do instrukcji niestandardowych ChatGPT. Możesz również użyć pliku czaty.txt obok profilu. Rozmowa musi mieć uprawnienia do edycji Arkuszy Google. Polecenie access / list pokazuje zakres sterowania. Jednocześnie obsługiwane jest jedno polecenie. Wykorzystujemy obszar Sterowanie D5:F10 na opis protokołu.

## Migracja z 1.2.1

Zachowaj nazwę aplikacji, dane /data, google.json i profile.json. Wymagane są 3 karty Sterowanie, Encje, Raport o wymiarach co najmniej 10×7, 3000×7 i 300×7. Klucz usługi ma dostęp wyłącznie do arkusza. Zadbaj o prywatność arkusza oraz udziałów Samba. Edytor arkusza może sterować urządzeniami dopuszczonymi w profilu i zobaczyć ich nazwy, stany oraz wybrane dane diagnostyczne. Kod jednorazowy blokuje powtórki, nie identyfikuje autora.

Nowa wersja wymaga roli manager, zapisu do /config oraz montowania konfiguracji Core z możliwością zapisu. Sprawdź te uprawnienia przed instalacją. Przed pierwszym przejściem wykonaj osobną pełną kopię z poziomu HA, pobierz ją oraz zachowaj klucz odzyskiwania. Nie uruchamiaj dwóch instancji na jednym arkuszu. Aktualizacje inicjowane poza mostkiem, także automatyczne aktualizacje HA, omijają mechanizm sesji.

W profile.json trzy wymagane listy lights, climate i automation mają po 1–200 wpisów. Opcjonalne switches, covers i watch są listami identyfikatorów. Dodawaj wyłącznie urządzenia, które można bezpiecznie obsługiwać zdalnie. Wyklucz bramy, zamki, systemy zabezpieczeń i obwody krytyczne. Nowe urządzenia z obsługiwanych domen pojawiają się w Encje. Zapis wymaga wpisu w profilu. W Sterowanie widać pięć pierwszych lamp. Pole tariffs może zawierać np. {"sensor.energy_today":1.1} w PLN/kWh. Koszt jest szacunkiem dla całego wskazania konkretnego licznika.

## Dysk Google

1. Na prywatnym komputerze w osobnym katalogu umieść authorize_drive.py i dane klienta OAuth typu aplikacja komputerowa pod nazwą desktop.json. Włącz Drive API dla klienta. Zainstaluj zależność poleceniem `py -m pip install google-auth-oauthlib requests`. Uruchom `py authorize_drive.py` i wybierz konto w przeglądarce. Generator tworzy folder Franek Backup i uprawnienie drive.file. Upewnij się, że zgoda OAuth pozwala na długotrwałe odświeżanie.
2. Przechowuj wygenerowany vault.json jako tajny. Zapisz osobno pole password w menedżerze haseł poza HA. Umieść kopię vault.json w katalogu aplikacji obok profile.json. Nie wysyłaj plików uwierzytelniających do czatu ani repozytorium. Zachowaj ten sam folder, znacznik i hasło przy odnawianiu autoryzacji.
3. Do sesji służy pojedyncza zaszyfrowana pełna kopia Supervisora. Następuje wysłanie fragmentami, weryfikacja rozmiaru i SHA-256, oznaczenie pliku i trwałe usunięcie tylko starszych zweryfikowanych archiwów tego mostka ponad limit trzech. Potrzebne jest miejsce na chwilową czwartą kopię. Błąd zatrzymuje sesję. Niezweryfikowane pliki i lokalne kopie HA pozostają do kontroli przez właściciela. Monitoruj wolne miejsce. Zwykłe sterowanie, odczyt i symulacja nie robią kopii. W trakcie transferu obsługa arkusza czeka.
4. Odzyskiwanie poza mostkiem wymaga pobrania wybranego archiwum i odpowiadającej sumy z checksums.txt. Zachowaj ten wykaz również poza HA. Polecenie `py emergency.py kopia.tar SUMA_SHA256` sprawdza sumę i podstawową strukturę archiwum. Nie sprawdza hasła ani możliwości odtworzenia. Przywracaj z panelu kopii HA lub podczas konfiguracji świeżego HA OS, podając hasło. Wyłącz mostek do czasu sprawdzenia stanu. Brak automatycznego przywracania.

## Sterowanie

A2:C2 i potwierdzenia jak w 1.2.1. Limit parametru to 1500 znaków. Oprócz dotychczasowych poleceń dostępne są poniższe pary.

- report / technical, system / stats, apps / list, registry / summary, energy / cost, notify / test. Brak dostępnego API w raporcie oznaczamy null. Monitor zgłasza do HA utratę dostępności watch po 180 sekundach i powrót urządzeń. Działa w pętli aplikacji.
- simulate lub batch z parametrem [["light.example",{"brightness_pct":45}],["climate.example",20]]. Symulacja sprawdza składnię, dostępność, zakresy i sprzeczne cele. Nie przewiduje zachowania sprzętu. Obsługiwane są też rgb_color, color_temp_kelvin, switch on/off oraz cover open/close/stop. Wynik OK wymaga potwierdzenia stanem. Zatrzymanie rolety i długotrwały ruch mogą pozostać bez potwierdzenia. Przy błędzie wykonane operacje pozostają w mocy.
- preview i check działają bez zapisu. create, edit, undo, delete, run, stop, trigger, enable, disable, bridge_update, backup i maintenance tworzą wniosek. Do usunięcia i wyzwolenia użyj parametru confirm. Harmonogramy realizują reguły automation z at i days. Sterowanie istniejącą automatyzacją dopuszczoną w profilu przez on/off pozostaje bieżącym sterowaniem.
- maintenance przyjmuje {"ids":["automation.example"],"minutes":15}. Wstrzymuje tylko aktywne automatyzacje, bez przerywania rozpoczętych akcji. Wznowienie przez resume / confirm albo po terminie, gdy działa mostek i HA. Stan przetrwa restart. Przy awarii włącz je ręcznie. Do wznowienia następne sesje są blokowane.

## Sesja administracyjna

Cel session przyjmuje tablicę maksymalnie 20 par tekstowych, np. [["app:core_demo","restart"],["reload","script"]]. Własne reguły można przesyłać jako pojedyncze polecenia. Do prób z kopią służy test z parametrem tekstowym takim jak dla batch. Do samej kopii użyj backup / confirm.

Mostek zwraca numer wniosku. W katalogu aplikacji otwórz review_NUMER.json jako tekst i przejrzyj cały zakres. Tylko jeśli zgadzasz się ze wszystkimi operacjami, zmień nazwę dokładnie tego pliku na approved.json w ciągu 15 minut. Można zatwierdzić tylko ostatnią propozycję. Nie zatwierdzaj obcego zlecenia. Dostęp zapisu do katalogu daje uprawnienia administracyjne. Propozycja znika przed rozpoczęciem kopii. Raport A203:D203 zawiera numer, etap, liczbę obsłużonych operacji i identyfikator kopii. Po restarcie nie ma ponowienia. Sprawdź stan końcowy w HA. Pakiet zatrzymuje się po błędzie bez automatycznego cofania poprzednich kroków.

Dodatkowe operacje w session wymagają parametru tekstowego, także dla JSON.

- app:SLUG obsługuje start, stop, restart, install, uninstall oraz obiekt z boot, watchdog, auto_update. Sprawdź źródło aplikacji przed instalacją. Nie usuwaj usług niezbędnych do odzyskiwania.
- update:update.ENCJA przyjmuje wykrytą wersję. Dla mostka użyj bridge_update. restart_core przyjmuje confirm. Umieść operacje powodujące restart na końcu. reload obsługuje wskazane domeny reguł i pomocników.
- file:demo.yaml zapisuje YAML w podkatalogu franek konfiguracji HA. restore_file:demo.yaml cofa ostatnią zgodną rewizję. Nie ma dostępu do plików nadrzędnych przez te komendy. HA sprawdza jedynie konfigurację, którą faktycznie wczytuje. Sam zapis nie włącza pliku do konfiguracji. Traktuj treść YAML jak kod.
- registry:areas, floors, entities, devices i users zmieniają wybrane pola. Parametr to obiekt z identyfikatorem i zmianą np. {"entity_id":"light.example","name":"Lampa"}. Użytkownicy mają tylko zmianę nazwy poza właścicielem i kontami systemowymi. registry:integration_reload przyjmuje entry_id. registry:dashboard zastępuje cały istniejący panel fb- przez pojedynczą kartę encji na podstawie path, title, entities. Wcześniejsza treść zostaje w /data. Interfejsy WebSocket wymagają sprawdzenia zgodności na HA.

## Administracja i obsługa telefonu

Opcjonalnie dodaj owner_id w profile.json. Wpisz identyfikator swojego konta właściciela z HA, nie nazwę użytkownika. Po restarcie otwórz panel dodatku w HA na telefonie. Tylko wskazany identyfikator przekazany przez Ingress ma dostęp. Bez tego pola panel próbuje ustalić jedynego aktywnego właściciela z rejestru HA. Gdy identyfikacja zawiedzie, odmawia dostępu i pozostaje metoda plikowa. Nie przekierowuj portów. Zatwierdzenie w panelu zastępuje zmianę nazwy pliku. Zawsze porównaj numer wniosku i cały pakiet. Po restarcie wcześniejsze zgody tracą ważność. Kto może edytować katalog aplikacji, może zmienić właściciela panelu. Ogranicz dostęp do udziału.

Poniższe odczyty używają pary celu i parametru w arkuszu.

- inspect / automation:ID zwraca skrót rewizji starszej reguły i rozmiar sekcji. Podaj identyfikator konfiguracji, który może się różnić od nazwy encji. trace / automation:ID pokazuje do dziesięciu skrótów przebiegów, bez wartości zmiennych.
- integrations / list, hacs / list i repositories / list zwracają spisy. Dla aktualizacji HACS używa się update:update.ENCJA w sesji. Pobieranie nowych projektów i autoryzacja HACS pozostają w natywnym interfejsie.
- dashboard / fb-demo zwraca rewizję i układ typów kart. logs / supervisor oraz logs / app:SLUG zliczają kategorie w pierwszych 512000 bajtach. notify / dismiss usuwa testowy komunikat.

Operacje niżej umieszczaj w session jako pary. Drugie pole pary musi być napisem. Aby przekazać obiekt JSON, zamień go na tekst JSON przed zakodowaniem całej tablicy. Żadnych haseł, tokenów ani prywatnych danych w arkuszu.

- rule:automation:ID z obiektem zawierającym revision oraz changes edytuje wskazane pola istniejącej reguły. Działa też dla script i scene. rollback:automation:ID z confirm cofa ostatnią zgodną zmianę. Reguły fb_ mają odrębne create, edit i undo. Przed akceptacją przejrzyj kod i wszystkie wywołania usług.
- mobile:mobile_app_NAZWA przyjmuje krótki tekst. Dodaj mobile_app_NAZWA do lokalnej listy phones. account:ID obsługuje activate i deactivate dla zwykłych użytkowników. Konta administracyjne, hasła, MFA, przydzielanie ról, tworzenie i kasowanie kont obsługuj w HA.
- repository:add przyjmuje zaufany adres HTTPS repozytorium aplikacji GitHub. repository:remove przyjmuje ośmioznakowy identyfikator repozytorium. repository:refresh wymaga confirm. app_options:SLUG przyjmuje zmiany opcji dozwolonych w profilu app_fields, np. {"core_demo":["log_level"]}. Nie dodawaj pól poleceń, dostępu do plików ani sekretów.
- setup:DOMENA dotyczy prostego kroku bez poświadczeń. Dozwolone domeny określ w integrations. entry:ID przyjmuje reload lub remove. Usuwanie dotyczy wyłącznie removable_entries. Wieloetapowe formularze, OAuth i wpisywanie kluczy wymagają panelu HA.
- helper:DOMENA tworzy pomocnik nazwany od FB ze spacją. Obsługiwane domeny to input_boolean, input_number, input_text, input_datetime, timer i schedule. schedule:fb_NAZWA przyjmuje dni tygodnia po angielsku i przedziały HA.
- card z polami path, revision, view, index, op oraz card dodaje lub zmienia jedną kartę na panelu fb-. Indeksy od zera. Operacje add, replace i remove dotyczą zwykłych widoków z listą cards. Dla remove pomiń card. dashboard_undo:fb-demo z confirm przywraca ostatni zgodny zapis panelu.
- host_reboot z confirm zleca restart hosta. Aktualizację, restart lub maintenance umieszczaj na końcu. Wynik OBSŁUŻONO oznacza zakończenie obsługi żądań. Potwierdź faktyczny stan w HA. Wynik PRZERWANO po restarcie wymaga ręcznego sprawdzenia.

## Tryb awaryjny

Niezależny proces w tym samym kontenerze obserwuje pętlę aplikacji, wznawia ją po awarii i wstrzymuje po trzech szybkich awariach. Limit ciszy wynosi 5 minut, podczas sesji 4 godziny. Utworzenie pliku STOP w katalogu aplikacji zatrzymuje proces roboczy. Aby wznowić, usuń plik i zrestartuj aplikację. Przerwanie nie cofa skutków, może przerwać trwający transfer i nie zatrzyma operacji przekazanych do Supervisora. Jeśli aplikacja jest zatrzymana, ręcznie przywróć automatyzacje wyłączone w trybie serwisowym. Awaria całego HA wymaga użycia kopii poza urządzeniem.

## Zakres weryfikacji

Przed użyciem funkcji administracyjnych potwierdź połączenie z arkuszem, dostęp właściciela do panelu i zapis kopii na Dysku. Sprawdź stan po restarcie. Rzeczywiste odtworzenie sprawdź na zapasowej instalacji. Operacje poza mostkiem nie uruchamiają kopii mostka. Router i multimedia pozostają poza zakresem. Poświadczenia, MFA, część operacji HACS, złożone formularze i odtwarzanie pozostają w interfejsach HA. Zatwierdzanie administracji odbywa się poza arkuszem.

## Archiwalny protokół 1.2.1

W Sterowanie A2:C2 zapisuj jednocześnie trzy ciągi tekstowe. A2 to aktualny kod A4 (120 s), B2 to cel, C2 to parametr. Wynik C4 dotyczy kodu D4. Sprawdź również świeżość B4. Nie ponawiaj w ciemno poleceń, których wynik jest nieznany. Stany świateł są w A6:B10. Encje zawierają wybrane stany, nazwy, nastawy i czasy UTC, także dane ruchu. Arkusz nie przechowuje pełnego logu.

- diagnostics / check zwraca wersję oraz dostępność danych. logs / summary i history / identyfikator encji zapisują podsumowanie i maksymalnie 99 ostatnich zmian z 24 godzin w karcie Raport.
- Wpisz jako cel identyfikator dozwolonej encji. Parametr to on lub off dla światła lub automatyzacji. Dla termostatu w trybie heat użyj 16–24 stopni C w granicach urządzenia.
- Reguły korzystają z identyfikatorów fb_ i małych liter ASCII. Przykład podglądu to preview:automation:fb_demo z parametrem {"at":"18:00","steps":[["light.example","on"],["wait",30],["light.example","off"]]}. Zastąp light.example wpisem z listy lokalnej. Dostępne wyzwalacze to at, sun (sunrise lub sunset) albo motion (czujnik ruchu lub obecności). Opcjonalne days to lista skrótów mon–sun, dark to true. Sekwencja obejmuje maksymalnie 15 kroków i łącznie 3 godziny oczekiwania. Skrypt przyjmuje samo steps. Scena przyjmuje np. {"lights":{"light.example":"off"}}.
- Zamiast preview użyj create lub edit, aby zapisać. check i undo przyjmują parametr confirm. run uruchamia własny skrypt lub scenę. enable i disable dotyczą własnej automatyzacji. Cofnięcie edycji wymaga zgodności bieżącej konfiguracji z ostatnim zapisem. Nie usuwa nowo utworzonej reguły. Interfejsy konfiguracyjne zależą od wersji Core. Przy błędzie zapisu sprawdź konfigurację w HA przed ponowną próbą.
- bridge_update / numer wersji z Raport D206 zleca update.install z kopią, o ile istnieje jednoznaczna obsługiwana encja mostka i HA wykrył aktualizację. Stan po restarcie odczytaj w Raport A210:E210 i B198:B199. Automatyczne aktualizacje w samym HA działają niezależnie od tego polecenia. Nie gwarantują wykonania kopii przez mostek. Do aktualizacji używaj tylko zaufanego repozytorium. Mostek sam nie weryfikuje podpisów i nie uruchamia kodu przesłanego przez arkusz.

## Diagnostyka aktualizacji 1.2.1

Raport A213:E300 wymaga 300 wierszy. Pokazuje łączną liczbę encji update z API stanów oraz pierwsze 86 identyfikatorów, stanów, wersji i masek obsługiwanych funkcji. Pełna lista nazw i identyfikatorów trafia do karty Encje. Wyłączone encje mogą nie pojawić się w API. BRAK w A206 oznacza brak dopasowania identyfikatora, WIELE oznacza niejednoznaczność. W obu przypadkach mostek odmawia instalacji. Wykrycie innych aktualizacji nie daje możliwości ich instalowania.
