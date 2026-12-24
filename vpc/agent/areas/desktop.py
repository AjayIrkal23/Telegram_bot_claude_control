"""The desktop (contracts 10.3, 10.4): displays, programs, windows, clipboard, notifications, Face Guard and sharing.
The work stands in vpc/agent/desktop; here is only the table. `apps.snap_connect` is vpc-root's."""
from ..context import Stream, Topic
from ..desktop import apply, apps, clipboard, color, faceguard, follow, notify, permissions, sharing, topic, windows

HANDLERS = {
    "display.apply": apply.apply,
    "apps.icons": apps.icons, "apps.launch": apps.launch, "apps.open": apps.open_, "apps.autostart": apps.autostart,
    "apps.default": apps.default, "apps.permissions": permissions.permissions,
    "apps.permission": permissions.permission,
    "windows.activate": windows.activate, "windows.minimize": windows.minimize, "windows.close": windows.close,
    "windows.force_quit": windows.force_quit,
    "clip.get": clipboard.get, "clip.set": clipboard.set_,
    "notify.send": notify.send, "notify.forward": notify.forward,
    "guard.lock": faceguard.lock, "guard.unlock": faceguard.unlock,
    "color.set": color.set_, "sys.sharing": sharing.sharing,
}
TOPICS = {"displays": Stream(topic.watch),"apps": Topic(None, apps.topic), "windows": Topic(2, windows.topic),
          "guard": Topic(2, faceguard.topic)}


async def setup(app) -> None:
    await notify.setup(app)


async def teardown(app) -> None:
    await notify.teardown(app)
    await clipboard.teardown(app)
    follow.end(app)


async def caps(ctx) -> dict:
    env = await ctx.env()
    return {"face_guard": await faceguard.present(ctx), "extension": await windows.has_extension(ctx, env)}
