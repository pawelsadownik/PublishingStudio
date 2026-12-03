import argparse
import json
import mimetypes
import secrets
import threading
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

from PIL import UnidentifiedImageError

from . import editorial, empik, empik_book, empik_layout, layout, mystery, mystery_offer
from .providers import ProviderError
from .store import DATA, ROOT
from .studio import Studio


WEB = ROOT / "web"
MAX_BODY = 36 * 1024 * 1024
ALLOWED_STATIC = {"/": "index.html", "/style.css": "style.css", "/studio.js": "studio.js", "/mark.svg": "mark.svg"}
SECTIONS = {"all", "reader", "hints", "answer"}


class Handler(BaseHTTPRequestHandler):
    server_version = "Publishing Studio"

    def handle_request(self):
        try:
            if self.headers.get("Host") not in self.server.hosts:
                self.send_json({"error": "Nieprawidłowy adres lokalny."}, 403)
                return
            parsed = urlsplit(self.path)
            path = unquote(parsed.path)
            query = {key: value[0] for key, value in parse_qs(parsed.query).items()}
            if self.command == "GET":
                self.get(path, query)
            else:
                if self.headers.get("X-Studio-Token") != self.server.token:
                    self.send_json({"error": "Odśwież kartę aplikacji, aby zapisać zmiany."}, 403)
                    return
                self.mutate(path, query, self.read_body())
        except ProviderError as error:
            self.send_json({"error": str(error), "code": error.code}, 422)
        except (ValueError, KeyError, TypeError, UnidentifiedImageError) as error:
            self.send_json({"error": str(error) or "Sprawdź dane wejściowe."}, 422)
        except LookupError as error:
            self.send_json({"error": str(error)}, 404)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return
        except Exception:
            traceback.print_exc()
            self.send_json({"error": "Wystąpił błąd zaplecza. Szczegóły znajdują się w konsoli aplikacji."}, 500)

    do_GET = handle_request
    do_POST = handle_request
    do_PATCH = handle_request

    @property
    def studio(self):
        return self.server.studio

    def read_body(self):
        size = int(self.headers.get("Content-Length", 0))
        if not 0 <= size <= MAX_BODY:
            raise ValueError("Maksymalny rozmiar przesyłanego pliku to 36 MB.")
        raw = self.rfile.read(size)
        if self.headers.get_content_type() == "application/json":
            data = json.loads(raw) if raw else {}
            if not isinstance(data, dict):
                raise ValueError("Oczekiwano obiektu JSON.")
            return data
        return raw

    def send_data(self, data, mime, status=200, name=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'self'; object-src 'none'; base-uri 'none'")
        if name:
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, data, status=200):
        self.send_data(json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8", status)

    def get(self, path, query):
        if path in ALLOWED_STATIC:
            file = WEB / ALLOWED_STATIC[path]
            mime = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            self.send_data(file.read_bytes(), mime + ("; charset=utf-8" if file.suffix in {".js", ".css", ".html"} else ""))
            return
        if path == "/api/bootstrap":
            self.send_json({"token": self.server.token, "profiles": editorial.PROFILES, "data": str(DATA),
                            "empik": {"panel_url": empik.PANEL_URL, "formats": empik.FORMATS},
                            "mystery": {"titles": mystery.TITLES, "mechanisms": mystery.MECHANISMS,
                                        "document_types": mystery.DOCUMENT_TYPES, "brief_defaults": mystery.DEFAULT_BRIEF}})
            return
        if path == "/api/projects":
            self.send_json(self.studio.projects.list(deleted=query.get("trash") == "1"))
            return
        if path == "/api/providers":
            self.send_json(self.studio.providers.view())
            return
        row = path.strip("/").split("/")
        if row[:2] != ["api", "projects"] or len(row) < 3:
            raise LookupError("Nie znaleziono strony.")
        project = self.studio.projects.get(row[2])
        endpoint = "/".join(row[3:])
        if not endpoint:
            self.send_json(self.studio.public(project))
        elif endpoint == "preflight":
            self.send_json(self.studio.preflight(project))
        elif endpoint == "empik":
            self.send_json(self.studio.empik_editions(project["id"]))
        elif endpoint == "empik-report":
            self.send_json(self.studio.empik.report(project))
        elif endpoint == "empik-download":
            filename = query.get("file", "")
            data = self.studio.empik.download(project, filename)
            mime = mimetypes.guess_type(filename)[0] or "application/octet-stream"
            self.send_data(data, mime, name=filename)
        elif endpoint == "case-offer":
            self.send_json(mystery_offer.summary(self.studio, project))
        elif endpoint == "case-layout":
            _, report = mystery_offer.sample_layout(self.studio, project)
            self.send_json(report)
        elif endpoint == "case-front":
            self.send_data(mystery_offer.front(self.studio, project, query.get("variant", "a")), "image/png")
        elif endpoint == "case-material":
            name = query.get("file", "")
            data = mystery_offer.material(self.studio, project, name)
            self.send_data(data, mystery_offer.ARTIFACTS[name],
                           name=name if query.get("download") == "1" or name.endswith(".zip") else None)
        elif endpoint in {"layout", "preview", "proof"}:
            part = query.get("part", "interior")
            section = query.get("section", "all")
            if section not in SECTIONS:
                raise ValueError("Wybierz część książki.")
            guides = query.get("guides") if query.get("guides") == "reference" else query.get("guides") == "1"
            pdf, report = self.studio.render(project, part, section, guides)
            if endpoint == "layout":
                self.send_json(report)
            elif endpoint == "preview":
                index = max(0, min(report["pages"] - 1, int(query.get("page", 1)) - 1))
                if query.get("quality") == "large":
                    width = 1900 if part == "cover" else 1700
                else:
                    width = 1100 if part == "cover" else 760
                spread = part == "interior" and query.get("spread") == "1"
                if empik.is_empik(project) or spread and mystery.active(project):
                    section_item = next((entry for entry in report["sections"] if entry["page"] == index + 1), {})
                    image = empik_layout.preview(pdf, project, part=part, index=index,
                                                 guides=empik.is_empik(project) and bool(guides) and part == "interior",
                                                 spread=spread, width=width,
                                                 book_page=section_item.get("book_page"))
                else:
                    image = layout.render_page(pdf, index, width)
                self.send_data(image, "image/png")
            else:
                self.send_data(pdf, "application/pdf")
        else:
            raise LookupError("Nie znaleziono funkcji projektu.")

    def mutate(self, path, query, data):
        if path == "/api/projects":
            self.send_json(self.studio.public(self.studio.create(data)), 201)
            return
        if path.startswith("/api/providers/"):
            self.mutate_providers(path.rsplit("/", 1)[-1], data)
            return
        row = path.strip("/").split("/")
        if row[:2] != ["api", "projects"] or len(row) < 3:
            raise LookupError("Nie znaleziono działania.")
        project_id = row[2]
        endpoint = "/".join(row[3:])
        if not endpoint:
            project = self.studio.patch(project_id, data)
        elif endpoint == "trash":
            self.studio.trash_project(project_id)
            self.send_json({"deleted": True})
            return
        elif endpoint == "restore-project":
            project = self.studio.projects.set_deleted(project_id, False)
        elif endpoint == "derive-investigation":
            project = self.studio.derive_investigation(project_id, data)
        elif endpoint == "promote-investigation":
            project = self.studio.promote_investigation(project_id)
        elif endpoint == "empik":
            project = self.studio.create_empik(project_id, data)
        elif endpoint == "empik-package":
            self.send_json(self.studio.empik.build(self.studio.projects.get(project_id)))
            return
        elif endpoint == "press-package":
            bundle, name = empik_book.bundle(self.studio, self.studio.projects.get(project_id))
            self.send_data(bundle, "application/zip", name=name)
            return
        elif endpoint == "restore":
            project = self.studio.restore(project_id, data.get("version"))
        elif endpoint == "audit":
            project = self.studio.audit(project_id, data["kind"], data.get("item"))
        elif endpoint == "approve":
            project = self.studio.approve(project_id, data["kind"], data.get("item"))
        elif endpoint == "generate":
            project = self.studio.start_job(project_id, data)
        elif endpoint == "pause":
            project = self.studio.pause_job(project_id)
        elif endpoint == "proposal":
            project = self.studio.proposal(project_id, data.get("item"), bool(data.get("accept")), batch=bool(data.get("batch")))
        elif endpoint == "template":
            project = self.studio.import_template(project_id, data)
        elif endpoint == "image":
            apply = query.get("target") != "interior"
            result = self.studio.set_image(project_id, data, apply, variant=query.get("variant", "a"))
            if not apply:
                self.send_json({"asset": result})
                return
            project = result
        elif endpoint == "concept":
            project = self.studio.generate_image(project_id, data.get("directions", ""),
                                                 nano_banana=data.get("nano_banana") is True, variant=data.get("variant", "a"))
        elif endpoint == "case-cover-swap":
            project = self.studio.swap_case_covers(project_id)
        elif endpoint == "illustration":
            project = self.studio.generate_illustration(project_id, data.get("item", ""), data.get("directions", ""),
                                                       document=data.get("document"))
        elif endpoint.startswith("export/"):
            pdf, name = self.studio.export(self.studio.projects.get(project_id), endpoint.split("/")[1])
            self.send_data(pdf, "application/pdf", name=name)
            return
        else:
            raise LookupError("Nie znaleziono działania projektu.")
        self.send_json(self.studio.public(project))

    def mutate_providers(self, action, data):
        registry = self.studio.providers
        if action == "save":
            registry.save(data["config"], data.get("api_key"))
        elif action == "remove":
            registry.remove(data["id"])
        elif action == "route":
            registry.route(data["task"], data.get("provider_id"), data.get("model"))
        elif action == "test":
            self.send_json({"test": registry.test(data["id"], data["task"], data.get("model")), "settings": registry.view()})
            return
        elif action == "catalog":
            result = registry.catalog(data["id"], data["task"], data.get("model"))
            self.send_json({**result, "settings": registry.view()})
            return
        else:
            raise LookupError("Nieznane działanie dostawcy.")
        self.send_json(registry.view())


def main():
    parser = argparse.ArgumentParser(description="Publishing Studio")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    options = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", options.port), Handler)
    port = server.server_address[1]
    server.studio = Studio()
    server.token = secrets.token_urlsafe(32)
    server.hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    url = f"http://127.0.0.1:{port}/"
    print(f"Publishing Studio • {url}\nDane: {DATA}", flush=True)
    if not options.no_browser:
        threading.Timer(0.35, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
