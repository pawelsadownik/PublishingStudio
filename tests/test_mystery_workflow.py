import copy
from io import BytesIO
import json
from pathlib import Path
from shutil import rmtree
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

from PIL import Image
from pypdf import PdfReader

from kdp_studio import mystery, mystery_offer, studio
from kdp_studio.providers import ProviderError


class MysteryWorkflowTests(TestCase):
    def setUp(self):
        test_directory = Path(__file__).resolve().parents[1] / "tmp" / f"mystery-test-{uuid4().hex}"
        self.addCleanup(rmtree, test_directory, ignore_errors=True)
        with patch.object(studio, "DATA", test_directory):
            self.studio = studio.Studio()

    def wait_for_job(self, project_id):
        deadline = monotonic() + 15
        while project_id in self.studio.workers and monotonic() < deadline:
            sleep(.03)
        self.assertNotIn(project_id, self.studio.workers)
        return self.studio.projects.get(project_id)

    def test_derivation_and_exports_use_same_editable_reader_evidence(self):
        legacy = self.studio.create({"profile": "mystery", "demo": True, "seed": True, "language": "pl"})
        sample = self.studio.derive_investigation(legacy["id"], {})
        self.assertEqual(self.studio.projects.get(legacy["id"]), legacy)
        self.assertEqual([item["slot"] for item in sample["items"]], [0, 1, 2])
        self.assertEqual([item["difficulty"] for item in sample["items"]], [1, 3, 4])
        self.assertEqual(len({item["mechanic"] for item in sample["items"][1:]}), 2)
        self.assertFalse(any(mystery.checks(item) for item in sample["items"]))
        pdf, technical = mystery_offer.sample_layout(self.studio, sample)
        self.assertEqual(technical["issues"], [])
        self.assertEqual((technical["dimensions"]["trim_width_mm"], technical["dimensions"]["trim_height_mm"]), (145, 205))
        for item in sample["items"]:
            pages = [entry for entry in technical["sections"] if entry["item"] == item["id"] and entry["section"] == "reader"]
            self.assertEqual(len(pages), 2)
            self.assertEqual(pages[0]["book_page"] % 2, 0)
            self.assertEqual(set().union(*(entry["case_refs"] for entry in pages)),
                             {"opening", "question"} | {doc["id"] for doc in item["casefile"]["documents"]})
            self.assertIn("Werdykt i dowody", PdfReader(BytesIO(pdf)).pages[pages[1]["page"] - 1].extract_text())
        with ZipFile(BytesIO(mystery_offer.material(self.studio, sample, "materialy-oferty.zip"))) as bundle:
            self.assertNotIn("sprawa-00-rozwiazanie.pdf", bundle.namelist())
            text = PdfReader(BytesIO(bundle.read("sprawa-00.pdf"))).pages[0].extract_text()
            self.assertIn("Wykaz nacięć", text)
            self.assertIn("Rejestr odcisków", text)
            self.assertNotIn("Mira. A dopuszcza", text)
            self.assertNotIn(" min ", bundle.read("opis-oferty.txt").decode("utf-8-sig"))
        thumb = [mystery_offer.front(self.studio, sample, variant) for variant in "ab"]
        self.assertNotEqual(*thumb)
        for png in thumb:
            with Image.open(BytesIO(png)) as image:
                self.assertEqual(image.width, 155)
        self.assertTrue(self.studio.export(legacy, "cover")[0].startswith(b"%PDF-"))
        self.assertTrue(self.studio.export(legacy, "interior")[0].startswith(b"%PDF-"))

    def test_audit_blind_then_compare_and_resume_from_saved_author_dossier(self):
        project = self.studio.create({"profile": "mystery", "target": 3, "language": "en"})
        project_id = project["id"]
        self.assertEqual(project["title"], "The Story Falls Apart")
        for task in ("audit", "writing"):
            self.studio.providers.route(task, "agy")
        case0 = project["items"][0]
        plan = copy.deepcopy(project["items"][1]["casefile"])
        plan |= {"title": "The missing station card"}
        draft = {"opener": plan.pop("opener"), "documents": [], "hints": project["items"][1]["hints"],
                 "answer": project["items"][1]["answer"]}
        for doc in plan["documents"]:
            draft["documents"].append({"id": doc["id"], "text": doc["text"]})
            doc["fact"] = doc.pop("text")
        verdicts = {item["title"]: item["casefile"]["answer_candidate"] for item in project["items"]}
        verdicts[plan["title"]] = plan["answer_candidate"]
        calls = []

        def fake_provider(task, prompt, route):
            self.assertEqual(route["provider_id"], "agy")
            if task == "writing":
                if "before drafting reader prose" in prompt:
                    calls.append("plan")
                    return json.dumps(plan)
                self.assertIn("Dossier:", prompt)
                calls.append("draft")
                if calls.count("draft") == 1:
                    raise ProviderError("temporary error", "timeout")
                saved = self.studio.projects.get(project_id)
                self.assertEqual(saved["job"]["queue"][0]["planned"]["case"]["truth"], plan["truth"])
                return json.dumps(draft)
            if "Reader file:" in prompt:
                reader = json.loads(prompt.split("Reader file: ", 1)[1])
                self.assertNotIn('"truth":', prompt)
                self.assertNotIn('"answer_candidate":', prompt)
                self.assertNotIn('"fits":', prompt)
                calls.append("blind")
                return json.dumps({"verdict": verdicts[reader["title"]], "certainty": "unique",
                                   "citations": ["A", "B"], "alternative": "Ruled out using the records.",
                                   "reasoning": "A narrows the options, then B leaves one."})
            if "Case materials:" in prompt:
                self.assertEqual(calls[-1], "blind")
                data = json.loads(prompt.split("Case materials: ", 1)[1])
                self.assertIn("truth", data["author"])
                self.assertIn("A", data["printed_locations"])
                calls.append("compare")
                return '{"issues":[{"severity":"warning","document":"A","detail":"Review the source title.","suggestion":"Clarify who made the record."}]}'
            return '{"issues":[]}'

        with patch.object(self.studio, "provider", side_effect=fake_provider):
            with self.assertRaises(ValueError):
                self.studio.promote_investigation(project_id)
            result = self.studio.audit(project_id, "item", case0["id"])
            self.assertEqual(calls, ["blind", "compare"])
            self.assertEqual(result["item_audits"][case0["id"]]["issues"][0]["page"], 4)
            case0["casefile"]["documents"][0]["text"] += "\nThe guides were fixed in place for this batch."
            changed = self.studio.patch(project_id, {"item": {"id": case0["id"], "casefile": case0["casefile"]}})
            self.assertFalse(self.studio.public(changed)["item_states"][case0["id"]]["current"])
            with self.assertRaises(ValueError):
                self.studio.approve(project_id, "item", case0["id"])
            self.studio.audit(project_id, "volume")
            self.studio.approve(project_id, "all")
            self.studio.promote_investigation(project_id)
            self.studio.audit(project_id, "brief")
            self.studio.approve(project_id, "brief")
            self.studio.start_job(project_id, {"scope": "volume"})
            stalled = self.wait_for_job(project_id)
            self.assertEqual(stalled["job"]["state"], "error")
            self.assertEqual(stalled["job"]["queue"][0]["planned"]["case"]["truth"], plan["truth"])
            self.studio.start_job(project_id, {"resume": True})
            done = self.wait_for_job(project_id)
        self.assertEqual((calls.count("plan"), calls.count("draft")), (1, 2))
        self.assertEqual(done["job"]["state"], "complete")
        self.assertEqual([item["slot"] for item in mystery.items(done)], list(range(4)))
        self.assertFalse(mystery_offer.summary(self.studio, done)["complete"])
        self.studio.approve(project_id, "all")
        approved = self.studio.projects.get(project_id)
        self.assertTrue(mystery_offer.summary(self.studio, approved)["complete"])

    def test_long_case_uses_four_facing_pages_without_splitting_an_exhibit(self):
        project = self.studio.create({"profile": "mystery", "language": "en"})
        item = project["items"][0]
        case = item["casefile"]
        for label in "CD":
            doc = copy.deepcopy(case["documents"][0])
            doc.update(id=label, title=f"Additional exhibit {label}", fits=case["candidates"])
            case["documents"].append(doc)
        for doc in case["documents"]:
            doc["text"] = "\n".join(f"Entry {index:02} · Archived copy for review." for index in range(1, 11))
        _, report = mystery_offer.sample_layout(self.studio, project)
        pages = [page for page in report["sections"] if page.get("item") == item["id"] and page["section"] == "reader"]
        self.assertEqual(len(pages), 4, report["issues"])
        self.assertEqual(pages[0]["book_page"] % 2, 0)
        self.assertFalse(studio.has_errors(report["issues"]))
        self.assertEqual(set().union(*(row["case_refs"] for row in pages[:2])), {"opening", "question", "A", "B"})
