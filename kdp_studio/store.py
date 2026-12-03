import copy
import json
import os
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("KDP_STUDIO_DATA", ROOT / "data")).resolve()
ID = re.compile(r"[a-f0-9]{12}")


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def token():
    return uuid.uuid4().hex[:12]


def read_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{token()}.tmp")
    try:
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


class Projects:
    def __init__(self, path):
        self.path = path
        self.path.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()

    def directory(self, project_id):
        if not ID.fullmatch(project_id):
            raise ValueError("Nieprawidłowy identyfikator projektu.")
        return self.path / project_id

    def assets(self, project_id):
        return self.directory(project_id) / "assets"

    def get(self, project_id, *, include_deleted=False):
        with self.lock:
            project = read_json(self.directory(project_id) / "project.json")
            if project is None:
                raise LookupError("Projekt nie istnieje.")
            if project.get("deleted_at") and not include_deleted:
                raise LookupError("Projekt jest w Koszu. Przywróć go, aby otworzyć.")
            return project

    def list(self, *, deleted=False):
        with self.lock:
            records = [read_json(path) for path in self.path.glob("*/project.json")]
        return sorted(
            [{key: value[key] for key in ("id", "profile", "language", "title", "updated", "demo", "ready")}
             | {"pages": value["settings"]["pages"], "items": len(value["items"]),
                "channel": value.get("channel", "kdp"), "source_id": value.get("source_id"),
                "format": value.get("empik", {}).get("format"), "deleted_at": value.get("deleted_at")}
             for value in records if bool(value.get("deleted_at")) == deleted],
            key=lambda item: item["deleted_at"] or item["updated"], reverse=True
        )

    def set_deleted(self, project_id, deleted):
        with self.lock:
            project = self.get(project_id, include_deleted=True)
            if bool(project.get("deleted_at")) != deleted:
                if deleted:
                    project["deleted_at"] = timestamp()
                else:
                    project.pop("deleted_at", None)
                write_json(self.directory(project_id) / "project.json", project)
            return project

    def save(self, project):
        with self.lock:
            project["updated"] = timestamp()
            write_json(self.directory(project["id"]) / "project.json", project)
        return project

    def change(self, project_id, action):
        with self.lock:
            project = self.get(project_id)
            action(project)
            return self.save(project)

    def history(self, project):
        fields = ("title", "author", "language", "brief", "plan", "items", "settings", "cover", "template")
        snapshot = {key: copy.deepcopy(project[key]) for key in fields}
        if project.get("text_blocks"):
            snapshot["text_blocks"] = copy.deepcopy(project["text_blocks"])
        if project.get("page_layouts"):
            snapshot["page_layouts"] = copy.deepcopy(project["page_layouts"])
        if project.get("investigation"):
            for key in ("investigation", "cover_alternate"):
                snapshot[key] = copy.deepcopy(project[key])
        if "empik" in project:
            snapshot["empik"] = copy.deepcopy({key: value for key, value in project["empik"].items()
                                                if key not in {"submission_status", "product_url"}})
        last = project["history"][-1] if project["history"] else None
        if not last or last["snapshot"] != snapshot:
            project["history"] = (project["history"] + [
                {"id": token(), "at": timestamp(), "snapshot": snapshot}
            ])[-25:]

    def public(self, project):
        return project | {"history": [
            {key: entry[key] for key in ("id", "at")} for entry in reversed(project["history"])
        ]}
