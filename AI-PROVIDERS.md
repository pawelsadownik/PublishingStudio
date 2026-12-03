# Dostawcy AI w Publishing Studio

Otwórz **Dostawcy AI** i przypisz osobno dostawcę oraz model do pisania, audytu i obrazów. W **Połączeniach roboczych** przycisk **Testuj połączenie** pobiera katalog AGY, Gemini API lub endpointu zgodnego z OpenAI. Wybierz model z listy albo wpisz jego identyfikator ręcznie, a potem kliknij **Zapisz wybór**. Własny endpoint bez katalogu jest sprawdzany próbnym żądaniem i przyjmuje identyfikator ręcznie. Przycisk **Testuj** w **Zapisanych dostawcach** sprawdza odpowiedź wybranego modelu. Test obrazów może wykorzystać limit konta.

| Adapter | Pisanie | Audyt | Obrazy | Konfiguracja |
|---|---|---|---|---|
| Google Antigravity CLI | Tak | Tak | Nano Banana 2 | Studio wyszukuje `agy.exe` w PATH i w standardowym katalogu instalatora. Możesz także zapisać bezwzględną ścieżkę do pliku. W razie potrzeby zaloguj się w terminalu Windows poleceniem `agy acp --login`. Polecenie `agy models` pokazuje modele tekstowe dostępne na koncie. |
| Gemini API | Tak | Tak | Tak | Wklej klucz Gemini API. Do obrazów wybierz model obrazowy, np. `gemini-3.1-flash-image`. |
| API zgodne z OpenAI | Tak | Tak | Zależnie od endpointu | Podaj bazowy URL zakończony np. `/v1` oraz klucz, jeśli endpoint go wymaga. Zaznacz obsługiwane działania. |
| Własny endpoint HTTP | Tak | Tak | Zależnie od endpointu | Podaj pełny adres akcji POST, opcjonalny klucz Bearer i obsługiwane działania. |
| Demo | Tak | Tak | Tak | Wybierz ustawienia demonstracyjne lub użyj przykładowego projektu. |

Studio zapisuje połączenia, wybory modeli i wyniki testów w `providers.json` w katalogu danych aplikacji. Klucze API zapisuje jako zaszyfrowane pliki DPAPI w podkatalogu `credentials`. Do odczytu potrzebne jest konto Windows użyte do zapisu. Puste pole klucza zachowuje wcześniejszy klucz tego samego adresu. Opcja usunięcia klucza lub zmiana adresu usuwa poprzedni klucz. AGY korzysta bezpośrednio z własnej sesji logowania użytkownika.

AGY uruchamia się przez `subprocess` w tymczasowym katalogu. Studio przekazuje jeden komunikat JSON i sprawdza stan w końcowym zdarzeniu `result`. Przy obrazach zleca pracę wbudowanemu `image-generator` i pobiera zweryfikowany plik z artefaktów bieżącej rozmowy. Generowanie obrazu ma co najmniej 90 sekund na odpowiedź. [Tryb bez interfejsu AGY](https://antigravity.google/docs/cli/headless/) · [Modele Antigravity](https://antigravity.google/docs/models#additional-models)

Na karcie **Okładka** przycisk **Generuj przez Nano Banana** dodaje ilustrację pod tekst okładki. Na karcie **Wnętrze** otwórz sprawę lub ćwiczenie i wybierz **Ilustracja czarno-biała · Nano Banana**. Studio zapisuje grafikę w skali szarości i dodaje ją do wybranego elementu. Oba przyciski korzystają z lokalnej sesji Google i nie wymagają klucza Gemini API.

**Testuj** korzysta z istniejącej sesji i zwraca wynik przy sprawdzanej funkcji. Jeśli Studio zgłasza błąd sieci lub proxy, uruchom aplikację przez **Uruchom Studio.cmd** w zwykłej sesji Windows z dostępem do Google. Gdy wymagane jest logowanie, uruchom `agy acp --login` w terminalu. Otwórz wyświetlony adres Google w przeglądarce i ukończ logowanie zgodnie z instrukcją CLI. Jeśli Chrome się zamyka, możesz użyć Edge. [Logowanie z poziomu terminala](https://antigravity.google/docs/ide/extensions/acp/#authentication)

Gemini wywołuje `models/{model}:generateContent`. Używa części tekstowych do pisania i audytu oraz dekoduje `inlineData.data` przy generowaniu obrazów. Adapter zgodny z OpenAI używa `/chat/completions` i `/images/generations`. Endpoint obrazowy musi zwracać `data[0].b64_json`. [Gemini GenerateContent](https://aistudio.google.com/api-reference/generate-content) · [Gemini – generowanie obrazów](https://aistudio.google.com/docs/image-generation) · [Chat Completions](https://platform.openai.com/docs/api-reference/chat/create) · [Images](https://platform.openai.com/docs/api-reference/images/create) · [DPAPI](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata)

## Podłączenie własnego endpointu

1. Uruchom serwer przyjmujący metodę POST w wybranej ścieżce, na przykład `http://127.0.0.1:8081/generate`. Dla serwera zdalnego z kluczem użyj HTTPS.
2. Wybierz w Studio **Własny endpoint HTTP**, wpisz pełny URL i zaznacz dostępne działania. Dodaj klucz w polu poświadczeń, jeśli serwer wymaga nagłówka `Authorization: Bearer …`.
3. Przypisz identyfikatory modeli i przetestuj każde używane działanie. Poniżej znajduje się przykład żądania dla audytu.

```json
{
  "task": "audit",
  "model": "my-local-model",
  "prompt": "Oceń instrukcję ćwiczenia.",
  "schema": null
}
```

Dla pisania i audytu zwróć obiekt `{"text":"…"}`. Pole `schema` ma wartość `null` albo zawiera schemat odpowiedzi, który powinien spełnić JSON zakodowany w `text`. Dla obrazów zwróć `{"image_base64":"…"}` z danymi PNG, JPEG lub WebP w Base64. Serwer przyjmuje zadania o wartościach `writing`, `audit` i `images`. Typ odpowiedzi to `application/json`. Kompletny testowy serwer lokalny, który można wykorzystać jako punkt wyjścia, znajduje się w `tests/test_providers.py`.

## Dodanie protokołu w Pythonie

Utwórz podklasę `Adapter` w `kdp_studio/providers.py`, ustaw `name`, `capabilities` i `default_models`, a w razie potrzeby włącz `configurable_endpoint` i `accepts_key`. Metoda `generate(request)` dostaje `ProviderRequest` z zadaniem, modelem, poleceniem, limitem czasu oraz opcjonalnym schematem. Powinna zwrócić tekst dla pisania i audytu lub bajty obrazu dla koncepcji okładki. Błędy zgłaszaj jako `ProviderError` z komunikatem dla użytkownika i stabilnym kodem. Dodaj klasę do `ADAPTERS`. Rejestr odczyta metadane do wyboru działania i modelu. Poświadczenia są przekazywane w zapleczu jako `self.key`, a ustawienia połączenia jako `self.config`.

## Zakres weryfikacji

Na tym komputerze **Pisanie** i **Audyt** przeszły test w Studio z rzeczywistym Antigravity CLI **1.5.20** i zapisaną sesją Google. Dla Gemini, OpenAI-compatible i własnego adaptera użyto lokalnych serwerów testowych. Sprawdzono obsługę niepoprawnego klucza, przekroczenie limitu czasu, niedostępnego proxy, błędnej odpowiedzi, braku przypisania dostawcy i zapisu DPAPI.

```powershell
python -m unittest discover -s tests -p test_providers.py -v
```
