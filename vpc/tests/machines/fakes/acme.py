"""Let's Encrypt as Pebble, its own test server, under the real names: a proxy turns `/directory` into Pebble's `/dir`
and keeps the Host, so every address that Pebble hands out has the real name. Pebble asks the DNS of the test where a
name leads, and checks the PC over the stand-in front (test-machines.md 2)."""
import asyncio
import json
import ssl
from pathlib import Path

import aiohttp
from aiohttp import web

from vpc.tests.machines import names

PEBBLE = Path.home() / ".cache/vpc-tools/bin/pebble"
HOP = {"host", "connection", "keep-alive", "transfer-encoding", "content-length", "content-encoding"}


class _Dns(asyncio.DatagramProtocol):
    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, sender):
        made = names.answer(data, "127.0.0.1")
        if made:
            self.transport.sendto(made, sender)


class Acme:
    def __init__(self, folder: Path, cert: Path, key: Path, tls_port: int, ports):
        """`tls_port`: where the check of a name goes (the front); `ports()`: a free port of 127.0.0.1."""
        self.folder, self.cert, self.key, self.tls_port = folder, cert, key, tls_port
        self.listen, self.management = ports(), ports()
        self.http = ports()
        self.process = self.dns = self.session = self.runner = None
        self.port, self.root = 0, folder / "pebble-root.pem"

    async def __aenter__(self) -> "Acme":
        if not PEBBLE.is_file():
            raise RuntimeError("Pebble is missing: run vpc/tests/machines/tools.sh")
        loop = asyncio.get_running_loop()
        self.dns, _ = await loop.create_datagram_endpoint(_Dns, local_addr=("127.0.0.1", 0))
        config = self.folder / "pebble.json"
        config.write_text(json.dumps({"pebble": {
            "listenAddress": f"127.0.0.1:{self.listen}", "managementListenAddress": f"127.0.0.1:{self.management}",
            "certificate": str(self.cert), "privateKey": str(self.key), "httpPort": self.http,
            "tlsPort": self.tls_port, "ocspResponderURL": "", "externalAccountBindingRequired": False}}))
        with open(self.folder / "pebble.log", "ab") as log:
            self.process = await asyncio.create_subprocess_exec(
                "/usr/bin/setpriv", "--pdeathsig", "KILL", str(PEBBLE), "-config", str(config), "-dnsserver",
                f"127.0.0.1:{self.dns.get_extra_info('sockname')[1]}", stdout=log, stderr=log,
                env={"PEBBLE_VA_NOSLEEP": "1", "PEBBLE_WFE_NONCEREJECT": "0"})
        trust = ssl.create_default_context()
        trust.check_hostname, trust.verify_mode = False, ssl.CERT_NONE          # our own Pebble on 127.0.0.1
        self.session = aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=trust), auto_decompress=False)
        for _ in range(200):
            try:
                async with self.session.get(f"https://127.0.0.1:{self.management}/roots/0") as answer:
                    self.root.write_text(await answer.text())
                break
            except aiohttp.ClientError:
                if self.process.returncode is not None:
                    raise RuntimeError(f"Pebble did not start:\n{(self.folder / 'pebble.log').read_text()[-2000:]}")
                await asyncio.sleep(0.05)
        app = web.Application(client_max_size=1 << 20)
        app.router.add_route("*", "/{path:.*}", self._pass)
        self.runner = web.AppRunner(app, access_log=None, shutdown_timeout=1)
        await self.runner.setup()
        context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        context.load_cert_chain(self.cert, self.key)
        site = web.TCPSite(self.runner, "127.0.0.1", 0, ssl_context=context)
        await site.start()
        self.port = self.runner.addresses[0][1]
        return self

    async def _pass(self, request: web.Request) -> web.Response:
        path = "/dir" if request.path == "/directory" else request.path_qs
        headers = {k: v for k, v in request.headers.items() if k.lower() not in HOP} | {"Host": request.host}
        async with self.session.request(request.method, f"https://127.0.0.1:{self.listen}{path}", headers=headers,
                                        data=await request.read(), allow_redirects=False) as answer:
            body = await answer.read()
            return web.Response(status=answer.status, body=body, headers=[
                (k, v) for k, v in answer.headers.items() if k.lower() not in HOP])

    async def __aexit__(self, *_) -> None:
        if self.runner:
            await self.runner.cleanup()
        if self.session:
            await self.session.close()
        if self.process and self.process.returncode is None:
            self.process.kill()
            await self.process.wait()
        if self.dns:
            self.dns.close()
