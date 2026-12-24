"""The watcher for his phones (contracts 19.6). The actions push.* are vpc-root's; here is only what the agent sees."""
from ..push.watch import Watch


async def setup(app) -> None:
    app.spawn(Watch(app).run())
