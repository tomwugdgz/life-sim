# -*- coding: utf-8 -*-
"""批量调研模块测试。用本地假模型服务验证解析链路，不调用真实大模型。"""
import json
import os
import shutil
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from life_sim import research
from life_sim.cities import CityLibrary
from life_sim.persona import research_questions

REPLY = ("1. 听说过，邻居提过。\n"
         "2. 看起来挺新鲜。\n"
         "3. 4 分，价格能接受。\n"
         "4. 再便宜一点就买。\n"
         "5. 社区团购。\n"
         "6. 价格。\n"
         '{"awareness": "是", "intent": 4, "top_factor": "价格", "preferred_channel": "社区团购"}')


class StubHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(n)
        body = json.dumps({"choices": [{"message": {"content": REPLY}}]}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class TestResearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = CityLibrary()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
        cls.cfg = {"base_url": "http://127.0.0.1:%d" % cls.server.server_address[1],
                   "api_key": "test-key", "model": "stub-model"}
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.tmp = tempfile.mkdtemp(prefix="research_test_")

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_questions_carry_price_and_channel(self):
        qs = research_questions({"price": "39.9", "channel": "社区团购"})
        self.assertEqual(len(qs), 6)
        self.assertIn("39.9", qs[2])
        self.assertIn("社区团购", qs[4])

    def test_parse_answer(self):
        got = research.parse_answer(REPLY)
        self.assertEqual(got["summary"].get("intent"), 4)
        self.assertEqual(got["summary"].get("top_factor"), "价格")
        self.assertEqual(len(got["answers"]), 6)

    def test_parse_answer_without_json(self):
        got = research.parse_answer("我不太想说。")
        self.assertEqual(got["summary"], {})
        self.assertEqual(got["answers"], [])

    def test_batch_without_llm_keeps_answers_empty(self):
        res = research.run_batch(self.lib, 3, {"name": "测试品"}, city_codes=["110000"],
                                 names=["张三", "李四"], seed=5, use_llm=False, out_dir=self.tmp)
        self.assertFalse(res["llm_used"])
        self.assertEqual(res["stats"]["llm_answered"], 0)
        names = [r["name"] for r in res["records"]]
        self.assertEqual(names[0], "张三")
        self.assertEqual(names[1], "李四")
        self.assertNotIn(names[2], ("张三", "李四"))
        r0 = res["records"][0]
        self.assertFalse(r0["research"]["llm"])
        self.assertIn("未配置", r0["research"]["error"])
        self.assertIsNone(r0["research"]["intent"])
        self.assertTrue(r0["prompt"])
        self.assertIn("bazi", r0)
        self.assertIn("pillars", r0["bazi"])
        self.assertIn("type", r0["mbti"])

    def test_files_written_and_downloadable(self):
        res = research.run_batch(self.lib, 2, {"name": "测试品"}, city_codes=["110000"],
                                 seed=11, use_llm=False, out_dir=self.tmp)
        pj = os.path.join(self.tmp, res["file_json"])
        pc = os.path.join(self.tmp, res["file_csv"])
        self.assertTrue(os.path.isfile(pj))
        self.assertTrue(os.path.isfile(pc))
        with open(pj, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(len(data["records"]), 2)
        self.assertEqual(data["stats"]["n"], 2)
        with open(pc, encoding="utf-8-sig") as f:
            head = f.readline().strip().split(",")
        self.assertEqual(head, research.CSV_COLUMNS)
        self.assertTrue(research.read_file(res["file_json"], self.tmp))
        self.assertIsNone(research.read_file("../README.md", self.tmp))
        self.assertIsNone(research.read_file("research_../../etc", self.tmp))

    def test_batch_with_stub_model(self):
        res = research.run_batch(self.lib, 3, {"name": "测试品", "price": "39.9"},
                                 city_codes=["110000"], seed=21, cfg=self.cfg, out_dir=self.tmp)
        self.assertTrue(res["llm_used"])
        self.assertEqual(res["model"], "stub-model")
        r0 = res["records"][0]["research"]
        self.assertTrue(r0["llm"])
        self.assertEqual(r0["intent"], 4)
        self.assertEqual(r0["awareness"], "是")
        self.assertEqual(r0["top_factor"], "价格")
        self.assertEqual(r0["preferred_channel"], "社区团购")
        self.assertGreaterEqual(len(r0["answers"]), 1)
        self.assertEqual(res["stats"]["llm_answered"], 3)
        self.assertEqual(res["stats"]["intent_mean"], 4.0)
        self.assertEqual(res["stats"]["intent_ge4_share"], 1.0)


if __name__ == "__main__":
    unittest.main()
