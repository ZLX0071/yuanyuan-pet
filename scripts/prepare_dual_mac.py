"""Build an opt-in local Mac edition outside the source checkout."""
import ipaddress
import json
from pathlib import Path
import shutil
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def endpoint(path):
    if path is None:
        return "", "", ""
    cfg = json.loads(path.read_text())
    if set(cfg) != {"base_url", "model", "address"}:
        raise ValueError("Only base_url, model and address are allowed")
    url = cfg["base_url"].rstrip("/")
    parts = urlsplit(url)
    address = ipaddress.IPv4Address(cfg["address"])
    if (parts.scheme != "https" or not parts.hostname or parts.netloc != parts.hostname
            or parts.query or parts.fragment or not cfg["model"]
            or not any(address in ipaddress.ip_network(net) for net in
                       ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))):
        raise ValueError("Expected a private IPv4 address and an HTTPS service")
    return url, cfg["model"], str(address)


def prepare(dest, icon, config=None, *, preview=False):
    from prepare_community import prepare as community
    if dest.is_relative_to(ROOT) or (config and config.is_relative_to(ROOT)):
        raise ValueError("Keep private inputs and build output outside the repository")
    values = endpoint(config)
    community(dest, preview=preview, dual=True)
    package = dest / "src/yuanyuan"
    modules = ROOT / "packaging/dual"
    shutil.copyfile(modules / "local_profiles.py", package / "local_profiles.py")
    shutil.copyfile(modules / "work_service.py", package / "ai/work_service.py")
    (dest / "src/yuanyuan/ai/local_endpoint.py").write_text(
        f"WORK_URL, WORK_MODEL, WORK_ADDRESS = {values!r}\n")
    (dest / "build").mkdir(exist_ok=True)
    shutil.copyfile(icon, dest / "build/yuanyuan-white.icns")


if __name__ == "__main__":
    prepare(*(Path(arg).resolve() for arg in sys.argv[1:]))
