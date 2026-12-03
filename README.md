# Publishing Studio

Lokalna aplikacja Windows do redakcji, składu i przygotowania papierowych książek do Amazon KDP oraz Empik Selfpublishing. Profile Amazon KDP to **Murder Mystery** (6 × 9 cali), **Coding & Logic** (8,5 × 11 cali, 96 str.) i **ADHD-Friendly** (8 × 10 cali, 120 str.). Starszy profil kryminalny z dołączonym szablonem KDP na 144 strony jest nadal dostępny w gotowym demo i w istniejących projektach.

## Uruchomienie na Windows

Kliknij dwukrotnie **Uruchom Studio.cmd** albo uruchom w katalogu projektu.

```powershell
& '.\Uruchom Studio.cmd'
```

Przeglądarka otworzy [lokalne Studio](http://127.0.0.1:8765/). Zamknięcie terminala lub `Ctrl+C` zatrzymuje serwer uruchomiony w tym terminalu. Skrypt może skorzystać z bibliotek dołączonych do Codex. Na innym komputerze potrzebuje Pythona 3.11+ i przy pierwszym uruchomieniu instaluje biblioteki z `requirements.txt` w lokalnym katalogu `.venv`. Opcje `--port 8870` i `--no-browser` są przekazywane do serwera.

## Przebieg pracy

W **Bibliotece** możesz rozpocząć pracę od wylosowanego pomysłu. Ikona kosza przy projekcie przenosi go wraz z danymi do **Kosza**. Każde wydanie możesz przenieść lub przywrócić osobno.

We **Wnętrzu** włącz **Tryb skupienia**, żeby schować spis treści i zyskać więcej miejsca na edytor. W **Okładce** wybierz jedną z palet, żeby od razu porównać zestaw kolorów w podglądzie druku.

W podglądzie **Wnętrza** użyj **Dodaj tekst**, by wstawić nagłówek lub akapit nad treścią albo pod treścią wybranej części książki. Na stronie otwierającej rozdział możesz zastosować blok do jednego rozdziału albo do wszystkich. To samo okno pozwala edytować i usuwać dodane bloki.

**Uzupełnij cały tom** generuje brakujące elementy planu. **Wygeneruj tom od nowa** tworzy propozycje dla istniejących elementów. Możesz je porównać, zastosować lub odrzucić. Przygotowanie tomu demonstracyjnego korzysta z lokalnych wariantów. W oknie potwierdzenia możesz wybrać dostawców AI przypisanych do pisania i audytu.

1. W **Bibliotece** otwórz gotowe demo lub załóż projekt. Wybierz język książki. Przełącznik **PL / EN** w nagłówku zmienia niezależnie język interfejsu. W nowym projekcie możesz również włączyć lokalne dane demo i zacząć od pustej książki.
2. W **Briefie** ustaw odbiorców, cel, ton, plan i format druku. Uruchom audyt i zatwierdź brief przed pisaniem.
3. We **Wnętrzu** wybierz rozdział i wygeneruj jeden element, rozdział lub cały tom. Generowanie zapisuje ukończone pozycje po kolei. **Przerwij** zatrzymuje kolejkę po bieżącej pozycji. **Wznów** kontynuuje przerwaną pracę według zachowanej kolejki i ustawień dostawców.
4. Edytuj bloki oraz odpowiedzi i sprawdź wpływ zmian w podglądzie. Podgląd obejmuje całą książkę, część czytelnika i klucz. Przycisk **Podgląd** otwiera bieżącą stronę w dużym oknie. Przechodź między stronami przyciskami lub klawiszami strzałek. Możesz też wybrać numer strony z listy albo powiększyć obraz. Zmiana treści dezaktualizuje jej audyt. Propozycję regeneracji możesz porównać, zastosować lub odrzucić. **Historia** pokazuje ostatnie 25 zapisanych wersji.
5. W **Okładce** zmień osobne warstwy tekstu, wczytaj grafikę albo wygeneruj koncepcję. Sprawdź kadr, strefy i rezerwę na kod kreskowy. Podgląd może nakładać oryginalną stronę szablonu albo wyświetlać wyodrębnione prowadnice.
6. W **Audycie** sprawdź tom i zatwierdź poprawione elementy. W **Eksporcie** sprawdź wyniki kontroli technicznej, pobierz osobny PDF wnętrza i okładki oraz zatwierdź wersję do publikacji. Decyzję o przesłaniu PDF-ów do Amazon KDP podejmujesz na swoim koncie.

Pełna okładka korzysta z podpisanych wymiarów KDP oraz geometrii pola kodu i stref z PDF-u. Po zmianie formatu, papieru, druku lub liczby stron pobierz odpowiedni **anglojęzyczny PDF dla paperback, od lewej do prawej** z aktualnego kalkulatora. Import oczekuje oficjalnej strony KDP z wymiarami i rozpoznawalną geometrią wektorową. Dołączone trzy szablony są już przypisane do profili. [Kalkulator KDP](https://kdp.amazon.com/cover-templates) · [Wymagania dla okładki](https://kdp.amazon.com/en_US/help/topic/G201953020) · [Format i spad wnętrza](https://kdp.amazon.com/en_US/help/topic/GVBQ3CMEQW3W2VL6)

## Murder Mystery

1. Wybierz **Biblioteka → Murder Mystery → Utwórz próbkę**. Wybierz język, odbiorcę, ton, typy zagadek i docelową liczbę spraw poza Sprawą 00. Studio od razu tworzy Sprawę 00 oraz po jednej sprawie z dwóch wybranych typów. W starszym projekcie użyj przycisku **Utwórz próbkę z projektu** w **Briefie** lub **Publikacji**, aby zacząć osobną redakcję z jego danymi.
2. We **Wnętrzu** porównaj dokumenty na rozkładówce. Edytuj treść, źródło i znaczenie każdego materiału, prawdziwy przebieg, wiarygodną alternatywę, wskazówki i klucz. Ilustracja Nano Banana jest warstwą pomocniczą. Treść potrzebna do rozwiązania znajduje się w edytowalnych aktach.
3. Przypisz model do **Audytu** w ustawieniach dostawców. Audyt sprawy najpierw korzysta z samych akt czytelnika, potem porównuje werdykt i uzasadnienie z notatnikiem autora. Po zmianie akt lub rozwiązania sprawdź raport ponownie. Zapisany czas próby czytelniczej trafia do opisu jako mediana dopiero po zmierzeniu wszystkich reklamowanych spraw w ich aktualnych wersjach.
4. Po zatwierdzeniu trzech spraw wybierz **Przejdź do pełnego tomu**. Zatwierdź brief tomu, przypisz modele pisania i audytu, a potem wybierz **Uzupełnij cały tom**. Studio zapisuje plan dowodów danej sprawy przed pisaniem materiałów czytelnika. Zapisany plan pozwala wznowić generowanie od przerwanej sprawy.
5. W **Okładce** porównaj miniatury A i B o szerokości 155 px. Tytuł, podtytuł i autor są wspólne. W obu wariantach możesz wgrać plik PNG, JPEG lub WebP. **Użyj wariantu B** przełącza grafikę zastosowaną w wydaniu. Kontrola pełnego druku weryfikuje 300 DPI przy wybranym kadrze.
6. W **Publikacji → Materiały oferty** pobierz opis wyliczony z aktualnych akt, rozkładówkę Empik A5, próbkę czytelnika oraz pionową kartę Sprawy 00. Rozwiązanie i klucz pobierzesz osobno. **Eksport** próbki udostępnia PDF do testów w A5 i formacie KDP. Pełne wydanie korzysta z dotychczasowej kontroli papieru, stron, szablonu KDP i pakietu Empik.

## Publikacja w Empik Selfpublishing

1. W projekcie źródłowym otwórz **Publikacja → Empik Selfpublishing** i utwórz wydanie. Wybierz A5 lub B5, język PL lub EN oraz użycie dotychczasowej grafiki. Studio kopiuje treść i potrzebne grafiki do własnego katalogu wydania.
2. W **Briefie** ustaw margines wewnętrzny, próg szerokości napisu na grzbiecie i ewentualne puste strony. We **Wnętrzu** sprawdź skład z prowadnicami, przełącz widok strony lub rozkładówki i otwórz duży podgląd. W **Okładce** dobierz grafikę lub wygeneruj koncepcję przez ustawionego dostawcę obrazów.
3. W **Publikacji** uzupełnij autora, wydawcę, ISBN-13 przypisany wydaniu, kategorię, opis, cenę netto i dane o prawach. Jeśli użyto AI do treści lub okładki, wpisz i zatwierdź tekst ujawnienia. Zostanie dopisany do opisu w pliku z metadanymi.
4. Kliknij **Przygotuj pakiet i sprawdź pliki**. Pobierz osobno `srodek.pdf`, `okladka.pdf`, `okladka.jpg`, `dane-publikacji.txt` lub jedno archiwum ZIP. Użyj odnośników w raporcie, aby przejść do odpowiedniej strony albo pola. Po zmianie metadanych lub składu wygeneruj pakiet ponownie.
5. Skopiuj metadane i otwórz **Panel Autora Empik**. W Panelu prześlij pliki, wpisz dane i zatwierdź zgłoszenie. Status i opcjonalny adres produktu zapisz ręcznie w Studio.

W wydaniu książkowym B5 przycisk **Pobierz pakiet B5 z raportem** tworzy archiwum z PDF-em środka i okładki, JPG do karty produktu, metadanymi, pełną sprawą próbną, osobnym rozwiązaniem, zbliżeniem dowodu i raportem kontroli. Jeżeli brakuje wymaganych danych lub raport zawiera błędy, archiwum otrzymuje oznaczenie `roboczy`.

Profil Empik stosuje papier Creamy 70 g/m², spad 5 mm na wszystkich krawędziach i zakres 30–650 stron. Grzbiet jest liczony z faktycznego PDF-u, w tym z wakatów. Zaokrąglenie do wielokrotności sześciu dotyczy wzoru grzbietu. [Specyfikacja plików](https://selfpublishing.empik.com/strefa-wiedzy/przygotowanie-pliku-do-publikacji) · [Rozkładówka](https://selfpublishing.empik.com/strefa-wiedzy/jak-przygotowac-rozkladowke) · [Kalkulator grzbietu](https://storage.googleapis.com/selfpublishing-static-prod/Kalkulator%20EMPIK%20czarno%20bia%C5%82y.xlsx) · [Regulamin Empik](https://storage.googleapis.com/selfpublishing-static-prod/Regulamin_SelfPublishing.pdf)

Raport sprawdza gotowe pliki, w tym wymiary, czcionki, kolory, plik JPG i zgodność ISBN z kodem EAN-13. Ręcznie potwierdź przypisanie ISBN, prawa i treść opisu, kolejność i zamierzone wakaty, znaczenie elementów w strefach bezpieczeństwa oraz jakość fizycznej próby druku i kodu. Profil drukarni, złożone separacje lub sumę farb oznaczoną w raporcie jako wymagającą kontroli sprawdź w narzędziu prepress.

## Projekty i dostawcy

- Projekty są w `data/projects/<id>/project.json`. Każdy projekt ma własny podkatalog `assets`. Pliki KDP trafiają do `exports`, a wersjonowane pakiety Empik do `empik` w katalogu wydania. Kopia całego folderu zachowuje treść, historię, importowane szablony, obrazy i pakiety.
- Aby otworzyć zapisane wydanie na innym komputerze, skopiuj jego folder `<id>` do `data/projects` przed uruchomieniem aplikacji. Repozytorium zawiera kod i materiały startowe. Foldery `data`, `output` i `tmp` są lokalne.
- Konfiguracja dostawców i testy są w `data/ai/providers.json`, a klucze w zaszyfrowanych plikach DPAPI pod `data/ai/credentials`. Zmienna środowiskowa `KDP_STUDIO_DATA` pozwala wybrać inny katalog danych.
- Otwórz **Dostawcy AI**, dodaj lub edytuj połączenie, przetestuj wybrane działanie i przypisz osobno model do pisania, audytu i obrazów. AGY korzysta z sesji lokalnego CLI. Gemini wymaga klucza. Endpoint zgodny z OpenAI lub własny endpoint HTTP może wymagać klucza. [Instrukcja połączeń i kontrakt adaptera](AI-PROVIDERS.md)

Pisanie i audyt sprawdzono w Studio z AGY 1.5.20 i zapisaną sesją Google. Dla Gemini, OpenAI-compatible i własnego HTTP użyto lokalnych serwerów testowych. Status każdego połączenia i modelu sprawdzisz przez **Testuj** w ustawieniach dostawców.

## Testy

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
```

Test przeglądarkowy korzysta z działającego lokalnego serwera, Chrome i Playwright. Możesz wskazać instalację Playwright przez `KDP_PLAYWRIGHT`, plik Chrome przez `KDP_CHROME`, a adres serwera przez `KDP_TEST_URL`. Test tworzy zapisane projekty demonstracyjne i odkłada pobrane pliki w `tmp/browser`. Tryb `--smoke` sprawdza ekran startowy, język interfejsu, ustawienia dostawców i układ mobilny. Tryb `--empik` przechodzi przez przygotowanie i pobranie wydania A5 oraz B5.

```powershell
node tests/browser.cjs
node tests/browser.cjs --empik
node tests/browser.cjs --mystery
```
