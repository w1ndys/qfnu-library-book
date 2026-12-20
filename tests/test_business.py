"""Offline regression tests for login integration and business entry points."""
import importlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import ExitStack
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py"))

import config_loader
import get_bearer_token as bearer
import get_ids_token
from get_info import decrypt

CONFIG = {
    "USERNAME": "test-user",
    "PASSWORD": "test-password",
    "DATE": "tomorrow",
    "CLASSROOMS_NAME": ["西校区图书馆-三层自习室"],
    "SEAT_ID": [1001, 1001],
    "PUSH_METHOD": "",
}
MODES = [f"get_seat_tomorrow_mode_{number}" for number in (1, 2, 3)]
AUTH = "bearermock-token"
TICKET = bearer.CAS_URL + "?ticket=ST-example"


class OfflineTest(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch(
            "requests.sessions.Session.request",
            side_effect=AssertionError("Unexpected live network request"),
        ))

    def load_script(self, name):
        module = importlib.reload(importlib.import_module(name))
        self.stack.enter_context(patch.object(module, "load_config", return_value=CONFIG))
        module.read_config_from_yaml()
        self.stack.enter_context(patch.object(module, "send_message"))
        return module

    def test_local_credentials_and_environment_override(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            (directory / "config.yml").write_text('DATE: tomorrow\nUSERNAME: ""\nPASSWORD: ""\n', encoding="utf-8")
            (directory / "config.local.yml").write_text('USERNAME: "00123"\nPASSWORD: "local"\n', encoding="utf-8")
            with patch.object(config_loader, "__file__", str(directory / "config_loader.py")):
                with patch.dict(os.environ, {"QFNU_USER": "", "QFNU_PASS": ""}):
                    config = config_loader.load_config()
                    self.assertEqual((config["USERNAME"], config["PASSWORD"], config["DATE"]), ("00123", "local", "tomorrow"))
                with patch.dict(os.environ, {"QFNU_USER": "override", "QFNU_PASS": "override-pass"}):
                    config = config_loader.load_config()
                    self.assertEqual((config["USERNAME"], config["PASSWORD"]), ("override", "override-pass"))

    def test_bearer_exchange_keeps_login_session(self):
        self.assertIs(bearer.session, get_ids_token.session)
        first = Mock(status_code=302)
        second = Mock(status_code=302, headers={"Location": "http://libyy.qfnu.edu.cn/h5?cas=" + "x" * 32})
        user = Mock()
        user.json.return_value = {"member": {"name": "fixture", "token": "mock-token"}}
        with patch.object(bearer, "get_token", return_value=TICKET), \
                patch.object(bearer.session, "get", side_effect=[first, second]) as get, \
                patch.object(bearer.session, "post", return_value=user) as post:
            self.assertEqual(bearer.get_bearer_token("test-user", "test-password"), ("fixture", "mock-token"))
            self.assertEqual([call.kwargs["url"] for call in get.call_args_list], [TICKET, bearer.CAS_URL])
            self.assertEqual(post.call_args.kwargs["json"], {"cas": "x" * 32})

    def test_non_ticket_redirect_is_rejected(self):
        with patch.object(bearer.session, "get") as get:
            self.assertEqual(bearer.exchange_ticket(bearer.CAS_URL), (None, None))
            get.assert_not_called()
        self.assertFalse(bearer.has_cas_ticket("http://example.invalid/api/cas/cas?ticket=ST-example"))

    def test_three_reservation_modes(self):
        for name in MODES:
            with self.subTest(script=name), ExitStack() as stack:
                module = self.load_script(name)
                authenticate = stack.enter_context(patch.object(module, "get_bearer_token", return_value=("fixture", "mock-token")))
                stack.enter_context(patch.object(module, "get_segment", return_value="segment-1"))
                stack.enter_context(patch.object(module.time, "sleep"))
                if hasattr(module, "get_seat_info"):
                    stack.enter_context(patch.object(module, "get_seat_info", return_value=[{"id": "1001", "no": "1"}]))
                stack.enter_context(patch.object(module, "get_member_seat", return_value={"data": {"data": [{"statusName": "预约成功", "name": "1", "nameMerge": "fixture"}]}}))
                post = stack.enter_context(patch.object(module, "send_post_request_and_save_response", return_value={"msg": "预约成功"}))
                module.get_info_and_select_seat()
                authenticate.assert_called_once_with("test-user", "test-password")
                post.assert_called_once()
                url, payload, headers = post.call_args.args
                self.assertEqual(url, module.URL_GET_SEAT)
                self.assertEqual(headers["Authorization"], AUTH)
                self.assertEqual(json.loads(decrypt(payload["aesjson"])), {"seat_id": "1001", "segment": "segment-1"})
                self.assertTrue(module.FLAG)

    def test_failed_auth_stops_all_business_scripts(self):
        for name in MODES + ["check_in", "sign_out"]:
            with self.subTest(script=name):
                module = self.load_script(name)
                with patch.object(module, "get_bearer_token", return_value=(None, None)):
                    with self.assertRaises(SystemExit) as stopped:
                        module.get_auth_token()
                    self.assertEqual(stopped.exception.code, 1)
                self.assertEqual(module.AUTH_TOKEN, "")
                self.assertIsNone(module.TOKEN_TIMESTAMP)

    def test_check_in_with_simulated_response(self):
        module = self.load_script("check_in")
        response = Mock(text=json.dumps({"msg": "签到成功"}))
        with patch.object(module, "get_bearer_token", return_value=("fixture", "mock-token")), \
                patch.object(module.session, "post", return_value=response) as post:
            module.get_auth_token()
            module.lib_rsv(module.AUTH_TOKEN, module.USERNAME)
        data = json.loads(post.call_args.kwargs["data"])
        self.assertEqual(data["authorization"], AUTH)
        self.assertEqual(json.loads(decrypt(data["aesjson"])), {"method": "checkin"})
        self.assertIn("签到成功", module.MESSAGE)

    def test_sign_out_with_simulated_response(self):
        module = self.load_script("sign_out")
        with patch.object(module, "get_bearer_token", return_value=("fixture", "mock-token")), \
                patch.object(module, "get_member_seat", return_value={"data": {"data": [{"statusName": "使用中", "id": "1001"}]}}), \
                patch.object(module, "send_post_request_and_save_response", return_value={"msg": "完全离开操作成功"}) as post:
            with self.assertRaises(SystemExit):
                module.go_home()
        self.assertEqual(post.call_args.args[:2], (module.URL_CHECK_OUT, {"id": "1001", "authorization": AUTH}))
        self.assertIn("签退成功", module.MESSAGE)


if __name__ == "__main__":
    unittest.main()
