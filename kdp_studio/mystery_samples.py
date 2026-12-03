"""Original, self-contained PL/EN cases available without a writing provider."""

from . import mystery


def _case(project, slot, kind, names, title, scene, question, truth, rival, steps, docs, hints, key):
    def pick(value):
        return mystery.label(project, value)

    answer, alternative, *others = names
    order = [*others, answer, alternative]
    pivot = slot % len(order)
    files = [
        {"id": chr(65 + index), "kind": doc_type, "title": pick(heading), "source": pick(source),
         "text": pick(text), "role": pick(role), "fits": [names[i] for i in fits]}
        for index, (doc_type, heading, source, text, role, fits) in enumerate(docs)
    ]
    return mystery.make_item({
        "mechanism": kind, "truth": pick(truth), "question": pick(question), "candidates": order[pivot:] + order[:pivot],
        "answer_candidate": answer, "alternative_candidate": alternative, "alternative": pick(rival),
        "deduction": list(pick(steps)), "opener": pick(scene), "documents": files,
    }, pick(title), list(pick(hints)), pick(key), slot, "sample")


def _intro(project, slot):
    return _case(project, slot, "provenance", ("Mira", "Lena", "Oskar"),
        ("Podmieniona karta", "The swapped card"),
        ("Konserwatorka otwiera gablotę z zegarem. Obok eksponatu leży karta podpisana jako oryginał. Na jej brzegu dostrzega trójkątne nacięcie, a na spodzie odcisk P-7. Oryginał nie miał żadnego z tych śladów. Każda z trzech osób przygotowała tylko jedną kopię. Nacięć ani odcisków później nie zmieniano.",
         "The conservator opens the clock display. Beside the clock lies a card labelled original. She finds a triangular notch on its edge and a P-7 stamp underneath. The original had neither mark. Each of three people prepared exactly one copy. No marks were changed afterwards."),
        ("Czyja kopia leży w gablocie?", "Whose copy is in the display?"),
        ("Mira wycięła kartę trójkątnym wykrojnikiem i pobrała tłocznik P-7. Tę kopię później omyłkowo wystawiono.",
         "Mira used the triangular punch and collected the P-7 stamp. That copy later went on display by mistake."),
        ("Lena miała ten sam wykrojnik. Jej karta nosi jednak odcisk P-3.", "Lena used the same punch, but her card bears P-3."),
        (("A: trójkąt dopuszcza Mirę i Lenę.", "B: P-7 dopuszcza Mirę i Oskara. Wspólna jest tylko Mira."),
         ("A: the triangle allows Mira and Lena.", "B: P-7 allows Mira and Oskar. Only Mira fits both.")),
        [
            ("record", ("Wykaz nacięć", "Punch register"), ("Zeszyt przy wykrojnikach", "Notebook by the punches"),
             ("Lena — trójkąt\nOskar — półkole\nMira — trójkąt",
              "Lena — triangle\nOskar — semicircle\nMira — triangle"),
             ("Zapis wyklucza kopię o innym nacięciu.", "This rules out a copy with a different notch."), (0, 1)),
            ("record", ("Rejestr odcisków", "Stamp register"), ("Wykaz z pracowni tłoczeń", "Stamp-room ledger"),
             ("Oskar — P-7\nMira — P-7\nLena — P-3",
              "Oskar — P-7\nMira — P-7\nLena — P-3"),
             ("Źródło pozwala odróżnić dwie karty z takim samym nacięciem.", "This distinguishes the copies with the same notch."), (0, 2)),
        ],
        (("Zapisz, jakie dwie cechy ma karta.", "Szukaj imienia, które pasuje do obu śladów jednocześnie."),
         ("List the two marks on the card.", "Look for a name that fits both marks at once.")),
        ("Mira. A dopuszcza Mirę i Lenę, B dopuszcza Mirę i Oskara. Lena odpada przez odcisk P-3, a kopia Oskara ma półkoliste nacięcie.",
         "Mira. A leaves Mira and Lena, while B leaves Mira and Oskar. Lena's stamp is P-3 and Oskar's notch is semicircular."))


def _witness(project, slot):
    return _case(project, slot, "witness", ("Nina", "Lidia", "Tomek", "Irek"),
        ("Słowo z zamkniętego pokoju", "A word from the locked room"),
        ("Po zamkniętej próbie radiowej prowadząca znalazła anonimową uwagę: „Na kartce pod mikrofonem napisano JASKUŁKA przez U”. Jeden z czterech dyżurnych opisał to, co sam odebrał podczas próby. Nikt z nich nie przekazywał pozostałym wydruków ani informacji o pisowni.",
         "After a closed radio rehearsal the host found an unsigned note: “The sheet under the microphone said JASKULKA without the accent.” One of four staff members recorded what they personally observed. They did not share the script or discuss its spelling."),
        ("Kto mógł zauważyć tę literówkę i zostawić uwagę?", "Who could have noticed that typo and left the note?"),
        ("Nina obejrzała błędną kartę, zanim korektor podmienił wydruk. Słuchacz nie mógł odróżnić obu pisowni ze słuchu.",
         "Nina read the faulty sheet before the editor replaced it. The two forms were pronounced the same way."),
        ("Lidia też czytała kartę w kabinie, więc pasuje do pochodzenia notatki. Weszła jednak już po wymianie wydruku.",
         "Lidia also read a sheet in the booth, making her plausible. But she entered after the replacement."),
        (("A: U i Ó brzmią tak samo. Literówkę można było zobaczyć wyłącznie na wydruku PRÓBA.",
          "Z B wynika, że Irek czytał egzemplarz realizatora, a Tomek miał tylko odsłuch.", "B umieszcza Lidię przy DŻINGLU. C pozwala ustalić, jaka karta była wtedy pod mikrofonem. Zostaje Nina."),
         ("A: the spellings sounded the same. The typo was only visible on REHEARSAL.",
          "B shows that Irek read the sound engineer's copy and Tomek only heard the feed.", "B places Lidia at JINGLE. C identifies the sheet present at that point. Only Nina remains.")),
        [
            ("record", ("Dwa wydruki", "The two script sheets"), ("Zestawienie tekstów z archiwum próby", "Rehearsal archive's script comparison"),
             ("PRÓBA: JASKUŁKA. EMISJA: JASKÓŁKA. U i Ó brzmią tak samo. W nagraniu nie literowano słowa. Jedyny egzemplarz PRÓBY leżał pod mikrofonem przy rozpoczęciu. Egzemplarz realizatora był kopią EMISJI.",
              "REHEARSAL: JASKULKA. BROADCAST: JASKÓŁKA. Both sounded the same in rehearsal and the word was not spelled out aloud. The only REHEARSAL copy started under the microphone. The sound engineer's copy was BROADCAST."),
             ("Rozróżnia kopię źródłową, prawidłowy odpis i odsłuch.", "Distinguishes the faulty source, the corrected copy and the recording."), (0, 1, 2)),
            ("record", ("Kolejność wejść", "Rehearsal running order"), ("Dziennik obsady studia", "Studio duty register"),
             ("PODKŁAD · Tomek, odsłuch na korytarzu.\nNUMER · Nina, czytanie przy mikrofonie.\nDŻINGIEL · Lidia, czytanie przy mikrofonie.\nMONTAŻ · Irek, egzemplarz realizatora.",
              "BED · Tomek, listening in the hallway.\nNUMBER · Nina, reading at the microphone.\nJINGLE · Lidia, reading at the microphone.\nEDIT · Irek, reading the sound engineer's copy."),
             ("Łączy osoby z momentami i nośnikami, bez podawania numeru wersji w kabinie.", "Links people to moments and sources without identifying the copy present in the booth."), (0, 1, 3)),
            ("witness", ("Wymiana karty", "Replacing the sheet"), ("Zeznanie korektora, który odebrał błędny wydruk", "Statement of the editor who collected the faulty sheet"),
             ("„Porównałem obie wersje po NUMERZE. Przed DŻINGLEM włożyłem EMISJĘ pod mikrofon i schowałem PRÓBĘ do zamykanej szafki. To była jedyna wymiana kart w kabinie.”",
              "“I compared the two copies after NUMBER. Before JINGLE I put BROADCAST under the microphone and locked the REHEARSAL sheet away. It was the only swap in the booth.”"),
             ("Sytuuje wymianę względem nazw sesji. Czytelnik dopiero z B przypisuje ją do osób.", "Pins the swap to session cues; the reader must map them to people using B."), (0, 2, 3)),
        ],
        (("Czy z odsłuchu da się rozpoznać, jak słowo zapisano?", "Zestaw dyżury z chwilą wymiany wydruku."),
         ("Can the feed tell you how a word was written?", "Place the two turns at the microphone on either side of the replacement.")),
        ("Nina. W A różnica dotyczy pisowni, więc Tomek z B nie mógł jej wychwycić w odsłuchu. Irek czytał kopię poprawnej EMISJI. Lidia czytała przy mikrofonie podczas DŻINGLA, a C umieszcza wymianę karty przed tym punktem. Błędną PRÓBĘ mogła zobaczyć Nina, która czytała NUMER.",
         "Nina. A makes the difference one of spelling, so Tomek's feed in B cannot reveal it. Irek read the corrected BROADCAST copy. Lidia read at the microphone during JINGLE, but C puts the swap before that cue. Nina read NUMBER while the faulty REHEARSAL sheet was still there."))


def _document(project, slot):
    return _case(project, slot, "document", ("Iga", "Sara", "Emil", "Kamil"),
        ("Protokół bez okładki", "The report without a cover"),
        ("Bez okładki został jeden z czterech protokołów. Na kartce widać okrągły otwór i zapis R2. Na nieprzezroczystej banderoli jest wypukły odcisk T. Każdy dyżurny wysłał jeden nieoznaczony protokół. Dokumenty przeszły przez cztery stanowiska, każde dokładnie raz.",
         "One of four reports has lost its cover. The sheet has a round hole and an R2 entry. An embossed T is visible on the opaque strip. Each person submitted one unmarked report. Every report visited the same four desks exactly once."),
        ("Kto wysłał protokół z odciskiem T na wierzchu banderoli?", "Who submitted the report with T embossed on top of the strip?"),
        ("Kontrola zrobiła otwór na protokole Igi. Rejestracja wpisała R2, Odbiór nakleił banderolę, a Oprawa wytłoczyła T na jej powierzchni.",
         "Inspection punched Iga's sheet. Registration wrote R2, Intake attached the strip, and Binding embossed T onto it."),
        ("Sara też przeszła przez Kontrolę i Rejestrację przed Oprawą. U niej Odbiór był ostatni i przykrył banderolą istniejący już odcisk.",
         "Sara also passed through Inspection and Registration before Binding. Her last desk was Intake, which covered the embossed T with the strip."),
        (("A: zapis R2 wymaga otworu jeszcze przed Rejestracją.", "C: T można wytłoczyć po wpisaniu kodu i na zastanej powierzchni.",
          "D: Odbiór musiał zastać R2, inaczej banderoli nie byłoby w ogóle.", "Odcisk na wierzchu banderoli wymaga Oprawy po Odbiorze.",
          "B: tylko droga Igi spełnia wszystkie zależności. U Sary banderola zasłoniłaby starszy odcisk."),
         ("A: R2 requires the hole to exist before Registration.", "C: Binding embosses T only after registration, on the surface already present.",
          "D: Intake had to find R2 already present to attach a strip.", "T on top of the strip puts Binding after Intake.",
          "B: only Iga's route satisfies the conditions. Sara's strip would hide the earlier T.")),
        [
            ("record", ("Otwór i wpis", "The hole and the entry"), ("Instrukcja Rejestracji", "Registration handbook"),
             ("Okrągły otwór wykonuje tylko Kontrola. W Rejestracji wpisuje się R2, jeśli otwór już istnieje, lub R1, jeśli jeszcze go nie ma. Wpisu się później nie aktualizuje.",
              "Only Inspection punches the round hole. Registration writes R2 if the hole is already there or R1 if it is not. The entry is never changed later."),
             ("Z R2 wyprowadza relację kolejności.", "Makes R2 a constraint on order."), (0, 1, 3)),
            ("record", ("Drogi protokołów", "Report routes"), ("Kwit obiegowy z podpisami dyżurnych", "Signed routing slip"),
             ("Sara: Kontrola → Rejestracja → Oprawa → Odbiór\nEmil: Rejestracja → Kontrola → Odbiór → Oprawa\nKamil: Kontrola → Odbiór → Oprawa → Rejestracja\nIga: Kontrola → Rejestracja → Odbiór → Oprawa",
              "Sara: Inspection → Registration → Binding → Intake\nEmil: Registration → Inspection → Intake → Binding\nKamil: Inspection → Intake → Binding → Registration\nIga: Inspection → Registration → Intake → Binding"),
             ("Przypisuje pełne trasy do osób. Bez odczytania śladów nie rozstrzyga pochodzenia.", "Maps people to complete routes. It cannot determine the sender without the marks."), (0, 1, 2, 3)),
            ("record", ("Suchy stempel T", "Embossed stamp T"), ("Instrukcja pracowni opraw", "Binding workshop instructions"),
             ("Oprawa tłoczy T tylko na protokole, który ma już wpis R1 lub R2. Matryca pozostawia odcisk na wierzchu zastanej powierzchni. Jeżeli jest tam banderola, T zostaje na niej.",
              "Binding embosses T only on a report already marked R1 or R2. The die leaves an impression on top of the current surface. If a strip is present, T is embossed onto it."),
             ("Ustala drugą relację kolejności niezależnie od kodu R1 lub R2.", "Establishes a second ordering constraint regardless of the R1 or R2 entry."), (0, 1, 2)),
            ("record", ("Banderola odbioru", "The intake strip"), ("Lista czynności przy Odbiorze", "Intake checklist"),
             ("Protokół z wpisem R2 dostaje sztywną kartonową banderolę. Zakrywa ona miejsce stempla, wraz z reliefem wcześniejszego odcisku. Pozostałe protokoły przechodzą bez banderoli.",
              "Intake attaches a stiff card strip to a report showing R2. It covers the stamp area and conceals the relief of any earlier impression. Other reports receive no strip."),
             ("Pozwala porównać, czy odcisk powstał przed banderolą czy na niej.", "Distinguishes an earlier hidden stamp from one placed atop the strip."), (0, 2, 3)),
        ],
        (("Liczy się, co każde stanowisko mogło zastać na kartce, zanim zostawiło swój ślad.", "Sprawdź trasę Sary i Igi. Co się stanie z T, jeżeli Odbiór nastąpi po Oprawie?"),
         ("At each desk, consider what was on the page before that desk left its mark.", "Compare Sara and Iga. What happens to T when Intake follows Binding?")),
        ("Iga. Z A wynika, że R2 wymaga wcześniejszej Kontroli. C i D pozwalają odtworzyć resztę trasy. Najpierw jest wpis R2, potem banderola, na końcu odcisk. W B Sara ma odwrotną kolejność dwóch ostatnich etapów. Jej odcisk zostałby pod banderolą. Emil dostałby R1 i nie miał banderoli. U Kamila Odbiór i Oprawa wypadają przed wpisaniem R2, więc na kartce nie ma ani banderoli, ani T.",
         "Iga. A makes Inspection before Registration necessary for R2. C and D give the rest: record R2, attach the strip, then emboss T. In B, Sara's last two stages are reversed, so her strip would hide T. Emil gets R1 and no strip. Kamil visits Intake and Binding before Registration, leaving no strip or stamp."))


def _visibility(project, slot):
    return _case(project, slot, "visibility", ("Lea", "Jan", "Roma"),
        ("Półka za przepierzeniem", "The shelf behind the screen"),
        ("Po zasunięciu przepierzenia ktoś zostawił wiadomość, że na północnej półce pojawił się notes z naderwanym grzbietem. Trójka gości stała wtedy przy oznaczonych stanowiskach. Goście nie przemieszczali się i nie dostali wiadomości od innych osób.",
         "After the screen was closed, someone left a note saying a notebook with a torn spine was now on the north shelf. Three visitors were at marked stations. They did not move or receive information from anyone else."),
        ("Kto widział północną półkę w chwili pojawienia się notesu?", "Who could see the north shelf when the notebook appeared?"),
        ("Lea stała przy S2, w zasięgu wzroku półki, i nie miała zasłoniętego okna.", "Lea was at S2, within sight of the shelf, with an unobstructed window."),
        ("Z S1 Jana półkę widać bez rolet, lecz jego okno było zasłonięte.", "Jan's S1 faces the shelf, but its blind was closed."),
        (("A: tylko stanowiska Jana i Lei wychodzą na półkę.", "B: w odpowiednim momencie otwarte były okna Lei i Romy."),
         ("A: only Jan's and Lea's stations face the shelf.", "B: at the relevant moment only Lea's and Roma's windows were clear.")),
        [
            ("map", ("Plan stanowisk", "Station plan"), ("Obchód budynku, pomiar z przymkniętym przepierzeniem", "Facilities survey with the screen shut"),
             ("S1 — Jan · okno na północną półkę.\nS2 — Lea · okno na północną półkę.\nS3 — Roma · ślepa ściana od strony półki, okno na ladę.",
              "S1 — Jan · window faces north shelf.\nS2 — Lea · window faces north shelf.\nS3 — Roma · solid wall toward shelf; window faces counter."),
             ("Plan daje kierunek widzenia bez konieczności odczytania obrazu.", "The sight lines are readable without an image."), (0, 1)),
            ("record", ("Stan osłon", "Blind positions"), ("Lista kontrolna obsługi sali", "Room attendant's checklist"),
             ("W chwili odkładania notesu: S1 — nieprzezroczysta roleta opuszczona. S2 i S3 — rolety podniesione.",
              "When the notebook was placed: S1 — opaque blind down. S2 and S3 — blinds up."),
             ("Lista sprawdza realną widoczność w odpowiednim momencie.", "This tests actual visibility at the relevant moment."), (0, 2)),
        ],
        (("Kierunek okna i jego stan to osobne warunki.", "Z planu wybierz stanowiska zwrócone ku półce, potem sprawdź osłony."),
         ("The direction of a window and its state are separate conditions.", "Find stations facing the shelf, then check the blinds.")),
        ("Lea. S2 jest skierowane ku półce i miało podniesioną roletę. S1 Jana byłoby dobrym punktem, gdyby nie opuszczona roleta. S3 Romy ma okno na ladę.",
         "Lea. S2 faces the shelf and its blind was up. Jan's S1 would have worked with the blind raised. Roma's S3 faces the counter."))


def _provenance(project, slot):
    return _case(project, slot, "provenance", ("Ewa", "Maja", "Kuba"),
        ("Klamra w pudełku", "The clasp in the box"),
        ("W pudełku oznaczonym jako nowe zamówienie leży klamra z niepasującą wkładką. Na spodzie zostały dwa równoległe rowki i wytłoczony znak K. Każda z trzech pracowni oddała jedną klamrę. Znak i rowki wykonano przed wysyłką.",
         "A box marked as a new order contains a clasp on a mismatched insert. Two parallel grooves and an embossed K are visible underneath. Each of the three workshops submitted one clasp. The marks were made before dispatch."),
        ("Z której pracowni wyszła klamra z pudełka?", "Which workshop made the clasp in the box?"),
        ("Ewa zostawiła podwójny rowek i użyła matrycy K.", "Ewa left a double groove and used die K."),
        ("Maja ma identyczną prowadnicę, ale jako jedyna użyła matrycy R.", "Maja has the same guide, but used die R."),
        (("A: dwa rowki pasują do Ewy i Mai.", "B: matrycę K pobrali Ewa i Kuba."),
         ("A: two grooves fit Ewa and Maja.", "B: Ewa and Kuba collected die K.")),
        [
            ("object", ("Ślady prowadnic", "Guide marks"), ("Karta porównawcza z pracowni konserwacji", "Conservation workshop comparison card"),
             ("Kuba — pojedynczy rowek. Maja — dwa równoległe rowki. Ewa — dwa równoległe rowki.",
              "Kuba — single groove. Maja — two parallel grooves. Ewa — two parallel grooves."),
             ("Rozpoznaje użyte narzędzie po kształcie śladu.", "Identifies the tool by the shape of the marks."), (0, 1)),
            ("record", ("Odbiór matryc", "Die checkout"), ("Kwit narzędziowni", "Tool-room receipts"),
             ("Maja — R; Ewa — K; Kuba — K. Każda pracownia użyła tylko wydanej jej matrycy.",
              "Maja — R; Ewa — K; Kuba — K. Each workshop used only its assigned die."),
             ("Rejestr matryc pochodzi z niezależnego etapu.", "Provides an independent mark from a separate stage."), (0, 2)),
        ],
        (("Porównaj kształt i literę osobno.", "Odrzuć klamry z niezgodną matrycą, potem wróć do rowków."),
         ("Compare the shape and letter separately.", "Rule out the wrong die and then look at the grooves.")),
        ("Pracownia Ewy. A dopuszcza też Maję, ale w B ma ona matrycę R. Kuba użył K, lecz zrobił pojedynczy rowek.",
         "Ewa's workshop. A also allows Maja, but B assigns her die R. Kuba used K, but left only one groove."))


def _sequence(project, slot):
    return _case(project, slot, "sequence", ("Anna", "Pola", "Igor"),
        ("List między dwiema plombami", "The letter between two seals"),
        ("W teczce odbiorczej znaleziono kartkę i trzy potwierdzenia, lecz wypadły z koszulki. Kartkę podpisano inicjałem, który się rozmazał. Kancelaria stwierdziła, że kartkę dołożono już po zdjęciu pierwszej plomby i przed założeniem nowej. Każda osoba była przy teczce tylko raz.",
         "A loose note and three receipts slipped out of a folder. The note's initial was smudged. The office determined the note was added after the first seal was opened and before a new one was applied. Each person handled the folder only once."),
        ("Kto obsługiwał teczkę pomiędzy zerwaniem starej plomby a założeniem nowej?", "Who handled the folder between the old and new seals?"),
        ("Anna obsługiwała teczkę podczas przerwy między plombami.", "Anna handled the folder while it was between seals."),
        ("Pola miała dostęp już po otwarciu, lecz dopiero po założeniu nowej plomby.", "Pola handled it after opening, but only after it had been resealed."),
        (("A: po zdjęciu pierwszej plomby teczkę obsługiwali Anna i Pola.", "B: przed ponownym zamknięciem obsługiwali ją Anna i Igor."),
         ("A: Anna and Pola handled the folder after the first opening.", "B: Anna and Igor handled it before resealing.")),
        [
            ("witness", ("Odbiór starej plomby", "Old seal collection"), ("Notatka kontrolerki, która odebrała zerwaną plombę", "Statement of the inspector who collected the broken seal"),
             ("„Igor odszedł, gdy stara plomba była jeszcze cała. Gdy odebrałam zerwaną plombę, do teczki podchodziły potem już tylko Anna i Pola.”",
              "“Igor left while the old seal was still intact. Once I collected the broken seal, only Anna and Pola handled the folder.”"),
             ("Ustala dolną granicę kolejności, bez godzin.", "Establishes the lower bound without clock times."), (0, 1)),
            ("record", ("Założenie nowej plomby", "Resealing record"), ("Karta kontroli wydania teczki", "Release control sheet"),
             ("Anna i Igor są na liście obsługi teczki przed założeniem nowej plomby. Pola podpisała się dopiero na liście wydania już zamkniętej teczki.",
              "Anna and Igor are on the pre-reseal handling sheet. Pola signed only on the release sheet after the folder had been resealed."),
             ("Ustala granicę zamknięcia przez inne źródło.", "Independently establishes the upper bound."), (0, 2)),
        ],
        (("Najpierw uporządkuj plomby i kartkę, potem osoby.", "Wykreśl osobę, która odeszła za wcześnie, i tę, która weszła za późno."),
         ("Order the seals and note first, then place the people.", "Rule out the person who left too early and the one who came too late.")),
        ("Anna. A wyklucza Igora, który był przy teczce przed otwarciem. B wyklucza Polę, która podpisała się po ponownym zamknięciu.",
         "Anna. A rules out Igor, who handled it before opening. B rules out Pola, who signed after resealing."))


def seed(project):
    authors = {"witness": _witness, "document": _document, "visibility": _visibility,
               "provenance": _provenance, "sequence": _sequence}
    first, second = project["investigation"]["mechanisms"][:2]
    return [_intro(project, 0), authors[first](project, 1), authors[second](project, 2)]
