"""Deterministic demonstration material and interpreters for structured puzzles."""

from copy import deepcopy
from itertools import permutations

from .demo_content import ADHD_TASKS, CODING_CONTEXTS, MYSTERY_CASES


def block(kind, text=None, **fields):
    result = {"type": kind, **fields}
    if text is not None:
        result["text"] = text
    return result


def mystery_solutions(model):
    names = model["candidates"]
    if not isinstance(names, list) or not 1 <= len(names) <= 7 or len(names) != len(set(names)):
        raise ValueError("Invalid candidate list")
    if model["kind"] == "mystery-candidates":
        return [name for name in names if all(name in rule for rule in model["eligible"])]

    solutions = set()
    for ordering in permutations(names):
        seats = {name: position for position, name in enumerate(ordering, 1)}
        tests = {"at": lambda a, b: a == b, "not_at": lambda a, b: a != b,
                 "before": lambda a, b: a < b, "next": lambda a, b: a == b + 1}
        if all(tests[relation](seats[name], seats[value] if value in seats else value)
               for relation, name, value in model["rules"]):
            solutions.add(ordering[model["target"] - 1])
    return [name for name in names if name in solutions]


def mystery_demo(number, language, difficulty, variant=False):
    pl = language == "pl"
    lang = int(pl)
    position = number % len(MYSTERY_CASES)
    titles, file_names, names, openings = MYSTERY_CASES[position]
    title = titles[lang]
    file_name = file_names[lang]
    turn = (position * 3 + position // 6 + int(variant)) % len(names)
    winner, rival, third, fourth = names[turn:] + names[:turn]
    model = {"kind": "mystery-candidates", "candidates": list(names), "expected": winner,
             "eligible": [[winner, rival], [winner, third]]}
    headings = ["Osoba", "Zapis", "Cecha"] if pl else ["Person", "Record", "Feature"]
    blocks = [block("text", openings[lang])]
    mechanic = ("records", "assignment-grid", "symbol-cipher", "witness-check", "weighted-total", "map-trace")[position % 6]
    question = "Czyj zapis najlepiej pasuje do obu śladów?" if pl else "Whose record matches both pieces of evidence?"
    if mechanic == "records":
        codes = [f"{letter}{4 + position // 6}" for letter in "MKL"]
        marks = ["półkole", "kwadrat", "koło"] if pl else ["semicircle", "square", "circle"]
        rows = {winner: [codes[0], marks[0]], rival: [codes[0], marks[1]],
                third: [codes[1], marks[0]], fourth: [codes[2], marks[2]]}
        blocks.extend([
            block("heading", f"Dowód rzeczowy · {file_name}" if pl else f"Exhibit · {file_name}"),
            block("table", headers=headings, rows=[[name, *rows[name]] for name in names]),
            block("text", f"Niezależna kopia ma zapis {codes[0]}. Na zachowanym rogu widać {marks[0]}." if pl
                  else f"The independent copy carries code {codes[0]}. The surviving corner shows a {marks[0]}."),
        ])
        proof = f"{codes[0]} + {marks[0]}"
        rival_clue = marks[1]
    elif mechanic == "assignment-grid":
        target = 2 if difficulty < 3 else 3
        if target == 2:
            rules = [["at", third, 1], ["next", rival, winner], ["not_at", fourth, 2]]
            clues = (f"{third} zajmuje pozycję 1. {rival} jest bezpośrednio po {winner}. {fourth} nie zajmuje pozycji 2." if pl
                     else f"{third} is in position 1. {rival} comes immediately after {winner}. {fourth} is not in position 2.")
            order = [third, winner, rival, fourth]
        else:
            rules = [["at", third, 1], ["before", fourth, winner], ["next", rival, winner]]
            clues = (f"{third} zajmuje pozycję 1. {fourth} jest przed {winner}. {rival} jest bezpośrednio po {winner}." if pl
                     else f"{third} is in position 1. {fourth} comes before {winner}. {rival} comes immediately after {winner}.")
            order = [third, fourth, winner, rival]
        model = {"kind": "mystery-grid", "candidates": list(names), "rules": rules, "target": target, "expected": winner}
        blocks.extend([
            block("heading", f"Przydział · {file_name}" if pl else f"Assignment · {file_name}"),
            block("text", ("Pozycje od 1 do 4 są różne. Każda osoba zajmuje dokładnie jedną. Z notatki zachowano trzy pewne informacje." if pl
                           else "Positions 1 through 4 are distinct. Each person has exactly one. Three facts from the note have been verified.")),
            block("text", clues),
            block("table", headers=["Osoba", "Pozycja"] if pl else ["Person", "Position"], rows=[[name, "____"] for name in names]),
        ])
        question = f"Kto zajmował pozycję {target}?" if pl else f"Who was in position {target}?"
        proof = ", ".join(f"{index + 1} · {name}" for index, name in enumerate(order))
        rival_clue = f"{order.index(rival) + 1}"
    elif mechanic == "symbol-cipher":
        code = "S C S" if difficulty < 3 else "T S C"
        decodes = {"S C S": "242", "T S C": "324"}
        colors = ["niebieski", "zielony", "biały"] if pl else ["blue", "green", "white"]
        rows = {winner: [decodes[code], colors[0]], rival: [decodes[code], colors[1]],
                third: [decodes["T S C" if code == "S C S" else "S C S"], colors[0]], fourth: ["432", colors[2]]}
        blocks.extend([
            block("heading", f"Szyfr · {file_name}" if pl else f"Cipher · {file_name}"),
            block("text", f"W legendzie S = 2, T = 3, C = 4. Na etykiecie widać kod {code}. Drugie źródło podaje kolor {colors[0]}." if pl
                  else f"The clerk's legend reads S = 2, T = 3, C = 4. The surviving code reads {code}. The second record gives the color as {colors[0]}."),
            block("table", headers=headings, rows=[[name, *rows[name]] for name in names]),
        ])
        proof = f"{code} → {decodes[code]} + {colors[0]}"
        rival_clue = colors[1]
    elif mechanic == "witness-check":
        time = 18 + position // 6
        features = ["pojedynczy dźwięk", "dwa dźwięki"] if pl else ["one chime", "two chimes"]
        rows = {winner: [f"{time}:15", features[0]], rival: [f"{time}:15", features[1]],
                third: [f"{time}:20", features[0]], fourth: [f"{time}:20", features[1]]}
        blocks.extend([
            block("heading", f"Zeznania · {file_name}" if pl else f"Statements · {file_name}"),
            block("text", ("Każdego świadka osobno zapytano, kiedy to się stało i co było słychać." if pl
                           else "Each witness was separately asked when it happened and what they heard.")),
            block("table", headers=[headings[0], "Godzina", "Dźwięk"] if pl else [headings[0], "Time", "Sound"], rows=[[name, *rows[name]] for name in names]),
            block("text", f"Godzina ze zdjęcia to {time}:15. Na nagraniu z tego momentu słychać pojedynczy dźwięk." if pl
                  else f"The photograph is timestamped {time}:15. The corresponding recording contains one chime."),
        ])
        question = "Które zeznanie zgadza się z oboma zapisami?" if pl else "Which statement agrees with both records?"
        proof = f"{time}:15 + {features[0]}"
        rival_clue = features[1]
    elif mechanic == "weighted-total":
        weight = 2 if difficulty < 3 else 3
        first = 2 + position // 6
        second = 3 + position // 6
        marks = ["matowy", "błyszczący"] if pl else ["matte", "glossy"]
        rows = {winner: [first, second, marks[0]], rival: [first + weight, second - 1, marks[1]],
                third: [first, second + 1, marks[0]], fourth: [first + 1, second, marks[1]]}
        total = first + weight * second
        blocks.extend([
            block("heading", f"Suma kontrolna · {file_name}" if pl else f"Check total · {file_name}"),
            block("table", headers=[headings[0], "A", "B", "Papier" if pl else "Paper"], rows=[[name, *rows[name]] for name in names]),
            block("text", f"Instrukcja na odwrocie podaje wzór A + {weight} × B. Zachowana suma to {total}. Papier jest matowy." if pl
                  else f"The instructions on the reverse give the formula A + {weight} × B. The surviving total is {total}. The paper is matte."),
        ])
        proof = f"{first} + {weight} × {second} = {total} · {marks[0]}"
        rival_clue = f"{first + weight} + {weight} × {second - 1} = {total} · {marks[1]}"
    else:
        starts = {winner: "F", rival: "E", third: "I", fourth: "J"}
        steps = "E, S" if difficulty < 3 else "E, S, W"
        ends = {"E, S": ["K", "J"], "E, S, W": ["J", "I"]}[steps]
        model["eligible"] = [[winner, rival], [winner]]
        blocks.extend([
            block("heading", f"Plan · {file_name}" if pl else f"Map · {file_name}"),
            block("diagram", "A B C D\nE F G H\nI J K L\nM N O P"),
            block("table", headers=[headings[0], "Początek" if pl else "Start"], rows=[[name, starts[name]] for name in names]),
            block("text", (f"Radio podaje {steps}. E to jedno pole w prawo, S w dół, W w lewo. Przy końcu ochroniarz widział tablice J i K. Ślad z karty znaleziono dokładnie przy {ends[0]}." if pl and difficulty < 3 else
                           f"Radio podaje {steps}. E to jedno pole w prawo, S w dół, W w lewo. Przy końcu ochroniarz widział tablice I i J. Ślad z karty znaleziono dokładnie przy {ends[0]}." if pl else
                           f"The radio gives {steps}. E moves one cell right, S down, and W left. The guard saw markers {ends[1]} and {ends[0]} near the end. The card trace was found exactly at {ends[0]}.")),
        ])
        question = f"Kto po tych krokach dotarłby do pola {ends[0]}?" if pl else f"Who would reach cell {ends[0]} after these steps?"
        path = f"F → G → K{' → J' if difficulty >= 3 else ''}"
        proof = path
        rival_clue = f"E → F → J{' → I' if difficulty >= 3 else ''}"
    model["visible"] = deepcopy(blocks[1:])
    blocks.extend([block("heading", "Pytanie" if pl else "Case question"), block("text", question)])
    if mechanic == "assignment-grid":
        hints = ["Ustaw najpierw osobę o znanej pozycji." if pl else "Place the person with a fixed position first.",
                 "Przetestuj parę, w której druga osoba musi stać bezpośrednio po pierwszej." if pl else "Test the pair where the second person must follow immediately."]
        reason = (f"Pełny przydział to {proof}. {rival} zajmuje pozycję {rival_clue}, stąd odpada." if pl
                  else f"The full assignment is {proof}. {rival} is in position {rival_clue}, which rules that person out.")
    elif mechanic == "map-trace":
        hints = ["Przepisz kierunki obok planu i przejdź po jednym polu." if pl else "Copy the directions beside the map and move one cell at a time.",
                 "Porównaj sąsiednie pola startowe E i F." if pl else "Compare the neighboring starts E and F."]
        reason = (f"Trasa to {proof}. Najbliższa alternatywa, {rival}, ma trasę {rival_clue}." if pl
                  else f"The path is {proof}. The closest alternative, {rival}, takes {rival_clue}.")
    else:
        hints = ["Zacznij od pierwszego zapisu i zaznacz pasujące wiersze." if pl else "Start with the first record and mark the rows that fit.",
                 "Rozstrzygnij między pozostałymi, odczytując drugą niezależną cechę." if pl else "Use the second independent feature to separate the remaining matches."]
        reason = (f"Zgodność obu śladów pokazuje {proof}. {rival} pasuje do pierwszej części, ale drugą ma inną ({rival_clue})." if pl
                  else f"The two matching clues give {proof}. {rival} fits the first clue, but the second entry differs ({rival_clue}).")
    caption = ("Wniosek wskazuje dopasowanie do dowodu w aktach." if pl else "The conclusion establishes the match to the exhibits in the case file.")
    return {"title": title, "blocks": blocks, "hints": hints, "answer": f"{winner}. {reason} {caption}", "model": model, "mechanic": mechanic}


def run_route(board, start, program):
    """Interpret F/L/R, bounded repeat, and STAR/EDGE conditionals."""
    vectors = [(0, -1), (1, 0), (0, 1), (-1, 0)]
    if not 1 <= len(board) <= 20 or not 1 <= len(board[0]) <= 20 or any(len(row) != len(board[0]) for row in board):
        raise ValueError("Invalid board shape")
    x, y, direction = start
    heading = "NESW".index(direction)
    if not 0 <= x < len(board[0]) or not 0 <= y < len(board) or board[y][x] == "#":
        raise ValueError("Invalid start")
    trace = [(x, y, direction)]
    steps = 0

    def execute(commands, depth):
        nonlocal x, y, heading, steps
        if depth > 5 or not isinstance(commands, list):
            raise ValueError("Invalid script nesting")
        for command in commands:
            steps += 1
            if steps > 300:
                raise ValueError("Program exceeds 300 operations")
            dx, dy = vectors[heading]
            ahead = (x + dx, y + dy)
            edge = not (0 <= ahead[0] < len(board[0]) and 0 <= ahead[1] < len(board))
            if isinstance(command, dict):
                if "repeat" in command:
                    repetitions = command["repeat"]
                    if type(repetitions) is not int or not 1 <= repetitions <= 12:
                        raise ValueError("Invalid repeat count")
                    for _ in range(repetitions):
                        if not execute(command["do"], depth + 1):
                            return False
                elif command.get("if") in {"STAR", "EDGE"}:
                    matches = edge if command["if"] == "EDGE" else board[y][x] == "*"
                    if not execute(command.get("then" if matches else "else", []), depth + 1):
                        return False
                else:
                    raise ValueError("Unknown compound command")
                continue
            if command == "F":
                if edge or board[ahead[1]][ahead[0]] == "#":
                    return False
                x, y = ahead
            elif command in {"L", "R"}:
                heading = (heading + (-1 if command == "L" else 1)) % 4
            else:
                raise ValueError("Unknown command")
            trace.append((x, y, "NESW"[heading]))
        return True

    valid = execute(program, 0)
    return {"valid": valid, "position": [x, y], "facing": "NESW"[heading], "trace": trace}


def show_commands(commands):
    parts = []
    for command in commands:
        if isinstance(command, str):
            parts.append(command)
        elif "repeat" in command:
            parts.append(f"REPEAT {command['repeat']} [{show_commands(command['do'])}]")
        else:
            parts.append(f"IF {command['if']} [{show_commands(command['then'])}] ELSE [{show_commands(command['else'])}]")
    return "; ".join(parts)


def coding_demo(number, language, variant=False):
    pl = language == "pl"
    index = number % len(CODING_CONTEXTS)
    chapter, local = divmod(index, 8)
    title = CODING_CONTEXTS[index][int(pl)]
    if local % 2 == 0 or chapter == 3:
        start = [1 + local % 3, 1 + (local // 2) % 2, "ESWN"[(local // 2 + chapter) % 4]]
        if chapter in {1, 2}:
            start[:2] = [2 + local // 4, 2]
        board = [list("......") for _ in range(6)]
        board[-1][-1] = "#"
        options = None
        if chapter == 0:
            program = [["F", "R", "F"], ["F", "L", "F", "F"], ["F", "L", "F"], ["F", "R", "F", "L", "F"]][local // 2]
        elif chapter == 1:
            program = [{"repeat": 2 + local // 4, "do": ["F", "R"]}, "L", "F"]
        elif chapter == 2:
            if local in {0, 4}:
                board[start[1]][start[0]] = "*"
            program = [{"if": "STAR", "then": ["R", "F"], "else": ["L", "F"]}, "L", "F"]
        else:
            start = [2 + local % 2, 1 + local // 3, "ESWN"[local % 4]]
            program = ["F", "R", "F"] if local < 4 else ["R", "F", "L", "F"]
            alternatives = [["F", "L", "F"], ["F", "R", "F"], ["R", "F", "L", "F"], ["F", "F"]]
            if local % 2 == 0:
                alternatives[2] = ["R", "F", "R", "F"]
            options = {label: alternatives[(slot + local) % 4] for slot, label in enumerate("ABCD")}
        if variant:
            start = [5 - start[0], 5 - start[1], {"N": "S", "S": "N", "E": "W", "W": "E"}[start[2]]]
            board = [list(reversed(row)) for row in reversed(board)]
        diagram = block("diagram", "  A B C D E F\n" + "\n".join(f"{row + 1} " + " ".join(cells) for row, cells in enumerate(board)))
        result = run_route(board, start, program)
        def coordinate(xy):
            return f"{'ABCDEF'[xy[0]]}{xy[1] + 1}"

        def show_trace(result):
            return " → ".join(f"{coordinate((x, y))} {facing}" for x, y, facing in result["trace"])

        target = coordinate(result["position"])
        direction = start[2]
        start_at = coordinate(start)
        description = (f"Start to {start_at}, kierunek {direction}. N oznacza górę, E prawo, S dół, W lewo. Znak # to przeszkoda." if pl
                       else f"Start at {start_at} facing {direction}. N is up, E right, S down, and W left. A # marks a barrier.")
        legend = ("F przesuwa o pole. L i R obracają w miejscu o 90° w lewo lub w prawo. Na przykład R z kierunku N obraca w kierunku E." if pl
                  else "F moves one cell. L and R turn 90° left or right without moving. For example, R while facing N turns you to E.")
        if chapter == 1:
            legend += (" REPEAT powtarza wszystko w nawiasach." if pl else " REPEAT runs all commands in brackets that many times.")
        if chapter == 2:
            legend += (" IF STAR wybiera pierwszy nawias na polu *, a w pozostałych przypadkach wybiera ELSE." if pl
                       else " IF STAR runs the first brackets on a * square, and runs ELSE otherwise.")
        blocks = [block("text", description), block("text", legend), diagram]
        if options:
            command = block("table", headers=["Wariant", "Kod"] if pl else ["Option", "Code"], rows=[[key, show_commands(value)] for key, value in options.items()])
            question = (f"Które programy kończą na {target}? Zaznacz wszystkie działające opcje." if pl
                        else f"Which programs end at {target}? Mark every working option.")
            tested = {key: run_route(board, start, value) for key, value in options.items()}
            accepted = [key for key, value in tested.items() if value["valid"] and value["position"] == result["position"]]
            answer = ("Poprawne programy · " if pl else "Working programs · ") + ", ".join(accepted) + ". "
            answer += ", ".join(f"{key} → {coordinate(value['position']) if value['valid'] else ('przeszkoda' if pl else 'blocked')}" for key, value in tested.items()) + "."
            answer += " " + ". ".join(f"{key} · {show_trace(tested[key])}" for key in accepted) + "."
            route_model = {"kind": "route-options", "options": options, "expected": accepted}
        else:
            command = block("diagram", show_commands(program).replace("; ", "\n"))
            question = "Na którym polu kończy program i w którą stronę patrzy robot?" if pl else "Which cell does the program finish on, and which way does the rover face?"
            answer = f"{target} {result['facing']}. {'Przebieg' if pl else 'Trace'} · {show_trace(result)}."
            route_model = {"kind": "route", "program": program, "expected": result["position"], "facing": result["facing"]}
        blocks.extend([command, block("text", question), block("writing", lines=6 + chapter)])
        route_model.update({"board": board, "start": start, "target": result["position"], "answer_tokens": [target], "visible": deepcopy([blocks[0], diagram, command])})
        return {"title": title, "blocks": blocks, "hints": ["Zapisuj pole i kierunek po każdej komendzie." if pl else "Record the cell and facing after each command."],
                "answer": answer, "model": route_model, "mechanic": "route-debug" if options else f"route-{chapter}"}

    if chapter == 0:
        objects = [["C", "A", "D", "B"], ["A", "D", "B", "C"], ["D", "B", "C", "A"], ["B", "D", "A", "C"]][local // 2]
        order = [2, 0, 3] if local < 5 else [3, 1, 0]
        if variant:
            order.reverse()
        letters = " ".join(objects[i] for i in order)
        example = "Na przykład polecenie »pozycja 2« dla listy X, Y, Z wybiera Y." if pl else "For example, the command 'position 2' picks Y from X, Y, Z."
        prompt = "Zapisz litery wskazane przez kroki programu, po kolei." if pl else "Write the letters named by the program steps, in order."
        headers = ["Pozycja", "Litera"] if pl else ["Position", "Letter"]
        mechanic = "sequence"
        data = block("table", headers=headers, rows=[[i + 1, val] for i, val in enumerate(objects)])
        script = block("diagram", " → ".join(str(i + 1) for i in order))
        solution = f"{letters}. " + ", ".join(f"{i + 1} → {objects[i]}" for i in order) + "."
    elif chapter == 1:
        repeat = local // 2 + 2 + int(variant)
        chunk = ["X", "O", "X"] if local < 5 else ["O", "O", "X"]
        prompt = "Rozwiń pętlę i policz wszystkie znaki X." if pl else "Expand the loop and count every X."
        example = "Na przykład REPEAT 2 [O X] daje O X O X." if pl else "For example, REPEAT 2 [O X] produces O X O X."
        mechanic = "loop-expansion"
        data = block("heading", "Odczytaj pętlę" if pl else "Read the loop")
        script = block("diagram", f"REPEAT {repeat} [{' '.join(chunk)}]")
        expanded = " ".join(chunk * repeat)
        solution = f"{expanded}. X = {repeat} × {chunk.count('X')} = {repeat * chunk.count('X')}."
    else:
        threshold = 3 + local // 2 + int(variant)
        entries = [threshold + 2, threshold - 1, threshold, threshold - 2, threshold + 1]
        labels = ["A", "B"]
        choices = [labels[int(value < threshold)] for value in entries]
        prompt = "Wpisz literę wyniku dla każdego wiersza." if pl else "Write the result letter for each row."
        example = "Znak ≥ znaczy »większe lub równe«. Na przykład 4 ≥ 4 jest prawdą." if pl else "The sign ≥ means 'greater than or equal to.' For example, 4 ≥ 4 is true."
        mechanic = "conditional-table"
        data = block("table", headers=["Wejście", "Wynik"] if pl else ["Input", "Output"], rows=[[value, "____"] for value in entries])
        script = block("diagram", f"IF n ≥ {threshold} [A] ELSE [B]")
        solution = ", ".join(f"{value} → {label}" for value, label in zip(entries, choices)) + "."
    return {"title": title, "blocks": [block("text", example), data, script, block("text", prompt), block("writing", lines=7)],
            "hints": ["Sprawdź każdy krok osobno." if pl else "Check one step at a time."], "answer": solution, "mechanic": mechanic, "model": None}


def adhd_demo(number, language, variant=False):
    pl = language == "pl"
    language_index = int(pl)
    position = number % len(ADHD_TASKS)
    chapter = position // 6
    titles, tasks, examples = ADHD_TASKS[position]
    blocks = [block("text", tasks[language_index]),
              block("heading", "Przykład" if pl else "Example"), block("text", examples[language_index]),
              block("writing", lines=6 + chapter + 2 * int(variant))]
    if position % 3 == 0 or variant:
        for_adults = (("Napiszcie po jednym pierwszym kroku i porównajcie pomysły.", "Write one first step each, then compare your ideas."),
                      ("Poproś dziecko, by pokazało kolejność na przykładzie znanych mu przedmiotów.", "Invite the child to show the order with familiar objects."),
                      ("Zapytaj, jakie miejsce jest łatwo zauważyć w trakcie tej rutyny.", "Ask which place is easy to notice during this routine."),
                      ("Podpowiedz, by zapisać tylko jedną rzecz, którą da się zrobić od razu.", "Invite the child to write one action they can do right away."))
        blocks.extend([block("heading", "Dla dorosłych · opcjonalnie" if pl else "For a grown-up · optional"), block("text", for_adults[chapter][int(not pl)])])
    check = ("Możliwa odpowiedź · " if pl else "One possible answer · ") + examples[language_index]
    check += (" Pasują też inne odpowiedzi, jeżeli opisują konkretną czynność." if pl else " Other answers work when they name a specific action.")
    return {"title": titles[language_index], "blocks": blocks, "hints": ["Zacznij od rzeczy, którą masz w zasięgu ręki." if pl else "Start with something you can reach."],
            "answer": check, "model": None, "mechanic": ("start", "split", "routine", "review")[chapter]}
