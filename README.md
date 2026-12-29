# Franek Bridge 2.0.2

[Konfiguracja AUTO, aktualizacja z 2.0.0 i sesje z dwiema kopiami](AUTO.md)

Tryb AUTO włącza się przez automatic_owner w konfiguracji aplikacji. Puste pole zachowuje działanie 2.0.0. Po włączeniu AUTO użyj nowych instrukcji czatu. Ustawienia prywatne pozostają lokalne.

## Dokumentacja trybu zgodności 2.0.0


Aplikacja do Home Assistant OS na amd64. Zachowuje protokół arkusza 1.2.1. Zmiany administracyjne wymagają zatwierdzenia i zweryfikowanej kopii na Dysku Google. Obsługa z innych rozmów wymaga skonfigurowania instrukcji ChatGPT i dostępu rozmowy do edycji Arkuszy Google.

- [Instalacja i aktualizacja z 1.2.1](INSTALL.md)
- [Konfiguracja, komendy i ograniczenia](franek_bridge_release/DOCS.md)
- [Historia zmian](franek_bridge_release/CHANGELOG.md)

## Uprawnienia

Aplikacja korzysta z administracyjnego API HA i roli manager Supervisora. Chroń dostęp do repozytorium, katalogu aplikacji i arkusza. Kod jednorazowy ogranicza powtórki, nie identyfikuje autora. Nie publikuj kluczy, profilu, treści prywatnych zleceń ani logów. Nie podłączaj alarmów, zamków i obwodów krytycznych do arkusza.

## Weryfikacja

Polecenia dla Pythona 3.13 w katalogu głównym

```sh
python -m pip install -r franek_bridge_release/requirements.txt
python tests/check.py
python -m unittest discover -s tests -p 'safety*.py'
```

Testy lokalne korzystają z symulowanych usług. Budowę obrazu i działanie na danej instalacji potwierdza dopiero uruchomienie na HA OS. Nie ma gwarancji zgodności wewnętrznych API z każdą wersją Core.
