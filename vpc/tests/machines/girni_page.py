"""The part of the way of girni (girni.py) that is done with a browser: the setup through its page, as a person at the PC
goes through it on a PC with the old bot, and one sign-in with name and password on the web."""
import json

from vpc.tests.machines import pageflow
from vpc.tests.machines.case import keep, pause, sh
from vpc.tests.machines.flows import HOME

NAME, PASSWORD = "ajay", "only-for-a-test-machine-login-1"                             # of a test machine only


async def page_answer(page) -> None:
    """A question of the setup, answered as on the PC that gets the app first; the rest as on a new one."""
    if page.title == "Do other people use this PC?":
        await page.to(("No, only me", "Yes, with"))     # Tab comes to the one that the setup proposes
        for _ in range(3):
            if (await page.read()).get("focused", ("", ""))[1].startswith("Yes, with my login"):
                break
            await page.press("down")
        await page.choose("Next")
    elif page.title == "Your bot":                      # the bot that runs on this PC is proposed
        await page.choose("Next")
        await pause(3)
        if (await page.read()).get("title") == "Your bot":      # it has a note about it: once more
            await page.choose("Next")
    elif page.title.startswith("Your bot answers"):
        await page.to("Yes")
        await page.press("spc")
        await page.choose("Next")
    elif page.title == "Name and password for the web":
        await page.to("Later")
        await page.press("up")                          # "Set it now"
        for field, text in (("Name", NAME), ("Password, at least", PASSWORD), ("Password again", PASSWORD)):
            await page.to(field)
            await page.type(text)
        await page.choose("Next")
    else:
        await pageflow.answer(page)


async def page_setup(world) -> None:
    """The first setup with --staging, through the page."""
    page = pageflow.Page(world)
    try:
        await page.start("vpc-test-girni-page", "--staging")
        asked, end = await pageflow.new_pc(page, page_answer)
        await page.choose("Close")
    finally:
        page.list_pictures()
    keep(world, "page.json", {"asked": asked, "end page": end})


async def web_sign_in(world) -> None:
    from vpc.tests.machines.cases.browser import browse
    from vpc.tests.machines.cases.page_login import HELPERS
    world.s.who["host"] = json.loads(await sh(world.m, f"cat {HOME}/.config/vpc/agent.json"))["host"]
    await browse(world, "computer", HELPERS + "await signedIn();\nawait shot('signed in on the web');",
                 {"user": NAME, "password": PASSWORD}, {}, 180)
