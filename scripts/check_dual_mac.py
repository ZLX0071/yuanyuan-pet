"""Run against a freshly prepared dual Mac tree. No network or Keychain access."""
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
from prepare_dual_mac import endpoint


def main(root):
    sys.path.insert(0, str(root / "src"))
    from yuanyuan.ai import provider as api
    with tempfile.TemporaryDirectory() as folder:
        config = Path(folder) / "test.json"
        good = dict(base_url="https://chat.example.invalid/v1", model="test", address="10.0.0.8")
        for bad in (dict(api_key="dummy"), dict(base_url="http://example.invalid"),
                    dict(address="127.0.0.1"), dict(address="8.8.8.8")):
            config.write_text(json.dumps({**good, **bad}))
            try:
                endpoint(config)
            except ValueError:
                continue
            raise AssertionError(bad.keys())
        config.write_text(json.dumps(good))
        url, model, addr = endpoint(config)
        with patch.object(api, "WORK_URL", url), patch.object(api, "WORK_ADDRESS", addr):
            conn = api._OfficeConnection("chat.example.invalid")
            assert conn.host == "chat.example.invalid" and conn._context.check_hostname
            with patch("socket.create_connection") as dial:
                conn._connect_direct((conn.host, 443), 3, None)
                dial.assert_called_once_with((addr, 443), 3, None)
            cfg = dict(keychain=True, api_key="dummy", base_url=url, model=model)
            client = api.Provider(cfg)
            assert not any(isinstance(h, api.urllib.request.ProxyHandler) for h in client._opener.handlers)
            assert any(isinstance(h, api._NoRedirect) for h in client._opener.handlers)
            client.cfg["base_url"] = "https://other.example.invalid"
            try:
                client.chat([])
            except api.AIError:
                pass
            else:
                raise AssertionError("changed destination")
    print("dual Mac endpoint tests passed")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
