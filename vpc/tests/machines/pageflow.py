"""The setup through its page, as a person at the PC goes through it (test-machines.md, "The setup in a machine"): the
keys are QEMU's, the page is the one that the machine's own Firefox shows, and where it stands is read through the
desktop's accessibility (fakes/pagereader.py). A picture of each page goes into out/<column>/pictures.json."""
import json
import shutil
from pathlib import Path

from vpc.tests.machines import image
from vpc.tests.machines.case import pause, sh, until
from vpc.tests.machines.cases.browser import listed
from vpc.tests.machines.machine import USER

READER = Path(__file__).with_name("fakes") / "pagereader.py"
THERE = "/var/tmp/vpc-pagereader.py"
# the questions of a new PC without an invitation (adding-a-pc.md 3), in their order
ASKED = ("Do you have an invitation?", "Name of this PC", "Do other people use this PC?", "Public address", "Your bot",
         "Tap Start in your bot", "Where are your projects?", "PIN for this PC", "Name and password for the web")
KEYS = {" ": "spc", "-": "minus", "_": "shift+minus", ".": "dot", ",": "comma", "/": "slash", "?": "shift+slash",
        ":": "shift+semicolon", "=": "equal", "+": "shift+equal", "~": "shift+grave_accent", "@": "shift+2"}


def key(one: str) -> str:
    """What is pressed on a US keyboard to type this character."""
    if one.isascii() and one.isalnum():
        return f"shift+{one.lower()}" if one.isupper() else one
    return KEYS[one]


class Page:
    def __init__(self, world):
        self.world, self.title, self.pictures = world, "", []

    async def start(self, unit: str, words: str = "") -> None:
        """As the entry "Set up Docketrun Assist" of the applications starts it; `words`: its arguments."""
        await self.world.m.put(READER, THERE)
        await sh(self.world.m, f"chmod 644 {THERE}")
        await sh(self.world.m, "gsettings set org.gnome.desktop.interface toolkit-accessibility true\n"
                 f"systemd-run --user -q --collect -p KillMode=process --unit={unit} docketrun-assist-setup {words}",
                 user=USER)

    async def press(self, *keys: str) -> None:
        for one in keys:
            await self.world.m.qmp("send-key", keys=[{"type": "qcode", "data": data} for data in one.split("+")])
            await pause(0.1)

    async def type(self, text: str) -> None:
        await self.press(*map(key, text))

    async def read(self) -> dict:
        said = await sh(self.world.m, f"/usr/bin/python3 -I -B {THERE}", user=USER)
        return json.loads(said) if said.strip() else {}

    async def wait(self, what: str, test, seconds: float = 90) -> dict:
        async def there():
            found = await self.read()
            return found if found and test(found) else None
        return await until(what, there, seconds, 1)

    async def next(self, seconds: float = 90) -> str:
        """The title of the page after the one that was taken last; its picture goes into the list."""
        found = await self.wait(f"a page after '{self.title}'", lambda one: one["title"] != self.title, seconds)
        self.title = found["title"]
        await self.picture(found["text"])
        return self.title

    async def picture(self, words: str) -> None:
        out, column = self.world.out, self.world.m.column
        file = f"screen-{len(self.pictures) + 1}.png"
        shutil.copyfile(await self.world.m.picture(), out / file)
        self.pictures.append({"file": f"{out.name}/{file}", "place": f"{out.name}, {column}", "text": words,
                              "what": self.title})

    def list_pictures(self) -> None:
        listed(self.world.out.parent, self.world.out.name, "screen", self.pictures)

    async def to(self, name: str) -> None:
        """Tab until what carries this name has the keyboard."""
        for _ in range(40):
            focused = (await self.read()).get("focused")
            if focused and focused[1].startswith(name):
                return
            await self.press("tab")
        raise AssertionError(f"'{name}' is not reached with Tab on '{self.title}'")

    async def choose(self, name: str) -> None:
        await self.to(name)
        await self.press("ret")


async def answer(page: Page) -> None:
    """The question on show, answered as a person with a new PC and a bot of his own answers it."""
    world, who = page.world, page.world.s.who
    if page.title == "Do you have an invitation?":
        await page.press("ret")                             # the empty field: "This is my first PC"
    elif page.title == "Name of this PC":
        await page.press("ctrl+a", *map(key, who["pc"]), "ret")
    elif page.title in ("Do other people use this PC?", "Name and password for the web"):
        await page.choose("Next")                           # as proposed: only he, and the web login later
    elif page.title == "Public address":
        await page.type(world.s.line)
        await page.press("ret")
    elif page.title == "Your bot":
        await page.type(who["token"])
        await page.press("ret")
    elif page.title == "Tap Start in your bot":
        found = await page.wait("the link for Start", lambda one: any("?start=setup-" in to for to in one["links"]))
        link = next(to for to in found["links"] if "?start=setup-" in to)
        world.s.telegram.say(f"/start {link.split('?start=')[1]}", who["owner"])     # his tap on Start
        await page.wait("Start has arrived", lambda one: "Waiting for Start" not in one["text"])
        await pause(2)                                      # the page asks the program who it was
        await page.choose("Next")
    elif page.title == "Where are your projects?":
        await page.press("ret")                             # the folders as proposed
    elif page.title == "PIN for this PC":
        await page.type(who["pin"])                         # the first field has the keyboard
        await page.to("PIN again")
        await page.type(who["pin"])
        await page.press("ret")
    else:
        raise AssertionError(f"the setup of a new PC asks nothing on '{page.title}'")


async def new_pc(page: Page, answer=answer) -> tuple[list[str], dict]:
    """From the first page to the end page: (what was asked, what stands on the end page). `answer(page)`: each
    question."""
    world, asked = page.world, []
    assert await page.next() == "Set up Docketrun Assist on this PC"
    await page.choose("Start")
    while await page.next() != "This is what will be done.":
        asked.append(page.title)
        await answer(page)
    found = await page.wait("the plan", lambda one: "Install" in one["buttons"])
    page.pictures.pop()                                     # that one may show "One moment …"
    await page.picture(found["text"])
    await page.choose("Install")

    async def asks():
        return await sh(world.m, "pgrep -f polkit-agent-helper || true")
    await until("the window that asks for the password", asks, 60)
    await pause(3)
    await page.type(image.password())
    await page.press("ret")
    end = f"{world.s.who['pc']} is set up."

    def over(one: dict) -> bool:
        return one["title"] == end or one["title"].startswith(("It did not work", "Stopped", "Put back"))
    found = await page.wait("the end of the setup", over, 1500)
    assert found["title"] == end, f"{found['title']} {found['text'][:600]}"
    page.title = end
    found = await page.wait("every line of the end page tried",
                            lambda one: one["title"] == end and "being tried" not in one["text"], 150)
    await pause(2)                                          # the code of the phone is asked for after the lines
    found = await page.read()
    await page.picture(found["text"])
    return asked, found


async def reopened(page: Page) -> dict:
    """[Close], and the program started again: what its page shows then."""
    await page.choose("Close")
    assert await page.next() == "You can close this window."

    async def gone():
        said = await sh(page.world.m, "pgrep -f '[i]nstall/main.py' >/dev/null || echo gone")
        return said.strip() == "gone"
    await until("the setup program has ended", gone, 60)
    await page.start("vpc-test-setup-again")
    name = page.world.s.who["pc"]
    found = await page.wait("the page with the menu", lambda one: one["title"] == name and one["buttons"], 90)
    page.title = name
    await page.picture(found["text"])
    await page.choose("Close")
    return found
