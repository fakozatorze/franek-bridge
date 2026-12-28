> **Wersja rozwojowa 2.0.0**. Nie wdrażaj na działającym HA. [Zakres i ograniczenia](franek_bridge_release/DOCS.md).

# Franek Bridge Release

Dodatek dla Home Assistant OS (amd64). Home Assistant buduje obraz na urządzeniu. Dodaj adres zaufanego repozytorium Git w sklepie aplikacji. Uruchom tylko jedną instancję dla danego arkusza. Instrukcja jest w pliku [DOCS.md](franek_bridge_release/DOCS.md).

## Bezpieczeństwo

Dodatek korzysta z administracyjnego API Core. Osoby z prawem edycji arkusza mogą sterować dopuszczonymi urządzeniami. Kod jednorazowy ogranicza powtórki, ale nie identyfikuje autora. Nie udostępniaj arkusza publicznie. Udostępnij tylko ten arkusz dedykowanemu kontu usługi. Edytorzy repozytorium mogą zmieniać przyszły kod aplikacji. Ogranicz zapis i chroń konto wieloskładnikowo.

## Wydania

Uruchom `python tests/check.py` z Pythonem 3.12+ i PyYAML. Zmieniaj numer w config.yaml, test.py i zestawie testowym razem. Wydania wymagające ręcznej migracji oznacz przez breaking_versions. Do publikacji użyj pojedynczego zatwierdzenia po przejściu testów. Nie publikuj plików konfiguracyjnych użytkownika, archiwów ani logów.
Testy rozszerzone uruchom poleceniem `python -m unittest discover -s tests -p "safety*.py"`.
