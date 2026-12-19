import unittest
import json
from vision import request, validate

class Vision(unittest.TestCase):
    def test_payload(self):
        self.assertEqual(request(b"\xff\xd8\xff")["messages"][0]["content"][0]["image"]["source"]["bytes"],"/9j/")
        with self.assertRaises(ValueError):
            request(b"texto")

    def test_review(self):
        item = dict(nombre="PVC", cantidad_visible=3, requiere_validacion=False)
        data = {"stopReason":"end_turn","output":{"message":{"content":[
            {"text":json.dumps({"materiales":[item]})}]}}}
        self.assertTrue(validate(data)["materiales"][0]["requiere_validacion"])
        data["stopReason"]="max_tokens"
        with self.assertRaises(ValueError):
            validate(data)

    def test_markdown(self):
        block = {'text': '```json\n{"materiales":[]}\n```'}
        response = dict(stopReason="end_turn", output={"message":{"content":[block]}})
        self.assertEqual(validate(response)["materiales"], [])
