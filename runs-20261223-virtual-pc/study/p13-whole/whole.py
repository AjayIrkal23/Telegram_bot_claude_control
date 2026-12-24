"""One run through every real part: page, front, door, agent, vpc-root, and the fake push service. Scratch, not part of the package."""
import base64, hashlib, json, subprocess, sys
from pathlib import Path
REPO = Path("/home/mercy/.cache/bot-next")
sys.path[:0] = [str(REPO), str(REPO / "vpc/tests/e2e")]
import stack as st
from vpc.tests.data.push.service import PushService

dist = Path(sys.argv[1])
news = json.loads((REPO / "vpc/changes.json").read_text())
with PushService() as service:
    real = st.PC._json
    def patched(self, name, data):
        if name == "root.json":
            data["push_api"] = service.url
        if name == "web/config.json":
            data.update(build=news[0]["build"], changes=news)
        real(self, name, data)
    st.PC._json = patched
    with st.Stack(dist) as stack:
        for pc in stack.pcs.values():           # the installer's step: each PC its own manifest
            (pc.dir / "web/manifest.webmanifest").write_text((dist / f"manifests/{pc.name}.webmanifest").read_text())
        der = subprocess.run(f"openssl x509 -in {stack.dir}/pc.pem -pubkey -noout | openssl pkey -pubin -outform der", shell=True, check=True, capture_output=True).stdout
        about = {**stack.about(), "push": service.url, "spki": base64.b64encode(hashlib.sha256(der).digest()).decode(),
                 "dirs": {n: str(p.dir) for n, p in stack.pcs.items()}}
        rc = subprocess.run(["node", str(Path(__file__).with_name("whole.mjs")), json.dumps(about)], timeout=100).returncode
        print("node ended with", rc)
        for name, pc in stack.pcs.items():
            log = "".join(p.read_text() for p in sorted((pc.dir / "root/log").glob("*.log"))) + (stack.dir / f"{name}-root.log").read_text() + (stack.dir / f"{name}-agent.log").read_text()
            print(name, "logs hold an address:", "/send/" in log, "| journal:", [l for l in (stack.dir / f"{name}-root.log").read_text().splitlines() if "notification" in l][:6])
            print(name, "agent errors:", [l[:200] for l in (stack.dir / f"{name}-agent.log").read_text().splitlines() if "rror" in l][:5])
        print("chat:", [ (c.get("text","")[:70], c.get("disable_notification")) for c in map(lambda l: json.loads(l).get("payload", json.loads(l)), stack.telegram.path.read_text().splitlines())][-8:])
        print("seen by the push service:", service.seen)
sys.exit(rc)
