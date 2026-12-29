# Franek Bridge 2.0.2

[Konfiguracja AUTO, aktualizacja z 2.0.0 i sesje z dwiema kopiami](AUTO.md)

Tryb AUTO włącza się przez automatic_owner w konfiguracji aplikacji. Puste pole zachowuje działanie 2.0.0. Po włączeniu AUTO użyj nowych instrukcji czatu. Ustawienia prywatne pozostają lokalne.

## Dokumentacja trybu zgodności 2.0.0


Wymagany jest Home Assistant OS na amd64 z Supervisorem. Zachowaj istniejącą aplikację Franek Bridge Release, jej repozytorium i dane. Aktualizacja jest oznaczona jako wymagająca uwagi właściciela. Użyj przycisku aktualizacji w Home Assistant. Nie rozpakowuj ZIP do local_apps przy migracji. Zmieniłoby to identyfikator aplikacji i oddzieliło jej dane.

## 1. Zabezpiecz obecną wersję

1. W HA przejdź do **Ustawienia → System → Kopie zapasowe**. Zrób pełną kopię z aplikacjami, pobierz ją i zachowaj klucz odzyskiwania poza urządzeniem. Przejście z 1.2.1 odbywa się poza mechanizmem kopii nowej wersji.
2. Upewnij się, że obok siebie są pliki `profile.json` oraz `google.json` w udziale Samba `app_configs`, w folderze kończącym się na `_franek_bridge_release`. Nie przenoś ich do GitHuba ani do czatu. Zachowaj kopię obu plików w prywatnym miejscu.
3. Korzystaj z jednego mostka na arkusz. Karty Sterowanie, Encje i Raport muszą mieć odpowiednio co najmniej 10, 3000 i 300 wierszy oraz po 7 kolumn. Obszar D5:F10 karty Sterowanie będzie zawierał opis protokołu. Przenieś własne notatki z tego obszaru. Dostęp edytora daje możliwość sterowania urządzeniami dopuszczonymi w profilu.

## 2. Zainstaluj raz

1. W HA otwórz **Ustawienia → Aplikacje → Sklep z aplikacjami**. W menu ⋮ odśwież repozytoria, jeśli aktualizacja jeszcze się nie pojawiła.
2. Otwórz zainstalowaną aplikację **Franek Bridge Release**. Sprawdź numer 2.0.0. Wybierz **Aktualizuj** i zachowaj opcję kopii, jeśli jest dostępna. Aplikacja potrzebuje roli manager, zapisu we własnym katalogu i dostępu do plików konfiguracji HA. Przejrzyj te uprawnienia. HA lokalnie buduje obraz i pobiera zależności z internetu.
3. Uruchom aplikację, jeżeli nie wystartowała. W logu oczekuj `Franek 2.0.0 start` i `Synchronizacja OK`. W arkuszu Raport B198 powinno pokazać 2.0.0, B199 powinno pokazywać świeży czas UTC. Sprawdź polecenie odczytu `diagnostics` z parametrem `check`. Bez pliku Drive odczyt, oświetlenie i temperatura pozostają dostępne. Edycja konfiguracji jest wstrzymana.
4. Wybierz **Otwórz interfejs WWW**. Mostek próbuje odczytać identyfikator aktywnego właściciela. Jeśli panel nadal zwraca 403 po kilku minutach, wpisz własny identyfikator użytkownika HA do pola `owner_id` w istniejącym profilu JSON i zrestartuj aplikację. Nie wstawiaj hasła ani tokenu. Panel działa przez HA, bez publicznego portu.

## 3. Jednorazowo połącz kopie z Dyskiem Google

Dotychczasowe konto usługi pozostaje przy arkuszu. Kopie wymagają oddzielnej zgody użytkownika na prywatny Dysk. Na laptopie użyj prywatnego katalogu poza repozytorium.

1. W projekcie Google Cloud włącz Google Drive API. Skonfiguruj klienta OAuth typu aplikacja komputerowa z dostępem drive.file. Podczas ograniczonego trybu zgody dodaj własny adres do użytkowników testowych. Do ciągłego działania sprawdź ważność zgody i możliwość odświeżania tokenu.
2. Zapisz pobrany plik klienta jako `desktop.json` obok `authorize_drive.py` z archiwum. W Windows z Pythonem i programem py otwórz PowerShell w tym katalogu i uruchom kolejno

```powershell
py -m pip install google-auth-oauthlib requests
py authorize_drive.py
```

3. W przeglądarce zatwierdź dostęp na właściwym koncie. Zostanie utworzony folder Franek Backup. Zachowaj plik `vault.json` w bezpiecznym miejscu, a pole password także osobno w menedżerze haseł. Skopiuj plik obok `profile.json`. Nie usuwaj pierwotnego hasła. Tworzenie nowego folderu nie usuwa starych kopii z poprzedniego folderu.
4. Zleć `backup` z parametrem `confirm`. W panelu aplikacji sprawdź numer i treść zlecenia. Zatwierdź. Po zakończeniu sprawdź Raport A203:D203 i obecność archiwum na Dysku. Przy pierwszej kopii zweryfikuj pobraną kopię i zaplanuj próbę odzyskania poza systemem mieszkania. Do czasu potwierdzenia nie zlecaj ryzykownych zmian.
5. Przy sesji zmian wykonywana jest jedna kopia całego HA. Mostek sprawdza rozmiar i sumę SHA-256 przed usunięciem nadmiarowych własnych kopii na Dysku. Potrzebne jest miejsce na chwilową czwartą kopię. Lokalnymi kopiami HA zarządza właściciel. Aktualizacje systemowe uruchomione poza mostkiem omijają tę ochronę.

## 4. Inne czaty ChatGPT

W panelu HA rozwiń **Obsługa w innych czatach**. Skopiuj prywatny tekst i dodaj go do dotychczasowych instrukcji niestandardowych w **Ustawienia → Personalizacja** w ChatGPT. Ten sam tekst jest w pliku `czaty.txt` tworzonym przy pierwszym uruchomieniu. Po zmianie arkusza korzystaj z bieżącej wersji w panelu. Dbaj o prywatność identyfikatora. Nie wpisuj tam kluczy.

W nowej rozmowie z dostępem do edycji Arkuszy Google poproś o odczyt wersji i czasu synchronizacji. Gdy aplikacja Dysk Google nie jest dostępna do zapisu, rozmowa nie będzie mogła wysłać polecenia. Nie wysyłaj dwóch poleceń równocześnie z różnych rozmów. Przed kolejnym poczekaj na potwierdzenie konkretnego kodu.

## Awaria i odzyskiwanie

Aby zatrzymać obsługę poleceń, zatrzymaj aplikację z panelu HA lub utwórz pusty plik STOP w jej folderze app_configs. Usuń go i uruchom aplikację po wyjaśnieniu awarii. Sprawdź działanie automatyzacji wyłączonych w trybie serwisowym. W razie nieudanej aktualizacji przywróć poprzednią aplikację z jej danymi z kopii. Pełne odtworzenie HA cofa także pozostałe zmiany. Sprawdzenie archiwum narzędziem emergency.py nie zastępuje odtworzenia.

## Instalacja od zera

Dodaj repozytorium https://github.com/fakozatorze/franek-bridge w sklepie HA lub skopiuj wyłącznie folder franek_bridge_release do local_apps i odśwież sklep. Wariant lokalny nie pobiera nowych wydań z GitHuba. Przy pierwszym uruchomieniu potrzebny jest własny, prywatny arkusz udostępniony dedykowanemu kontu usługi z uprawnieniami edytora, jego plik google.json i profile.json. Przykład struktury profilu znajduje się w dokumentacji aplikacji. Nie uruchamiaj drugiej instancji na tym samym arkuszu.
