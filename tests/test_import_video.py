"""영상 가져오기. 실제 Gemini는 부르지 않는다."""
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
try:
    HAS_PACKAGES = all(importlib.util.find_spec(m) for m in ("google.genai", "jsonschema"))
except ModuleNotFoundError:
    HAS_PACKAGES = False
URL = "https://www.youtube.com/watch?v=abc"


@unittest.skipUnless(HAS_PACKAGES, "server/requirements.txt 설치 필요")
class TestImportVideo(unittest.TestCase):
    def run_with(self, **changes):
        sys.path[:0] = [str(ROOT / "server"), str(ROOT)]
        from video import import_video as video
        found = {"title": "계란밥", "category": "밥", "servings": None, "servings_raw": None, "cooking_time": 5,
                 "cooking_time_raw": "5분", "difficulty": "보통", "ingredients_raw": "계란",
                 "ingredients": [{"name": "계란", "amount": None}],
                 "steps": [{"order_no": 1, "description": "계란을 굽는다"}], **changes}
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test"}), mock.patch.object(video.genai, "Client") as client:
            client.return_value.interactions.create.return_value.output_text = json.dumps(found)
            result = video.import_video(URL, None)
            self.assertEqual(client.return_value.interactions.create.call_args[1]["input"][0], {"type": "video", "uri": URL})
        return result

    def test_result_has_common_recipe_fields(self):
        result = self.run_with()
        self.assertEqual((result["title"], result["cooking_time_raw"], result["source_url"], result["schedule_steps"]),
                         ("계란밥", "5분", URL, []))

    def test_wrong_format_is_rejected(self):
        for changes in ({"difficulty": "초보환영, 보통, 어려움"}, {"steps": "굽는다"}, {"cooking_time": 0}):
            with self.subTest(changes=changes), self.assertRaises(Exception) as e:
                self.run_with(**changes)
            self.assertEqual(type(e.exception).__name__, "ValidationError")


if __name__ == "__main__":
    unittest.main()
