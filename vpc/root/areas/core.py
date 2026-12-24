"""The core actions of contracts 10.3 that vpc-root runs: auth.*, vpc.*, change.*_root, job.cancel_root."""
import asyncio

from vpc.common.protocol import VpcError

from ..auth.devices import clean_label


def _new_pin(rctx) -> str:
    pin = rctx.seal.data.get("new_pin") if rctx.seal else None
    if pin is None:
        raise VpcError("bad_args", "The new PIN is missing.")
    return pin


async def _lock(rctx, args, secret):
    rctx.core.sessions.lock(rctx.device, "expired")


async def _pin_set(rctx, args, secret):
    await rctx.core.pins.set(_new_pin(rctx), first=True)


async def _pin_change(rctx, args, secret):
    """Whoever changes the PIN may fear that somebody knows the old one: every other device is locked."""
    await rctx.core.pins.set(_new_pin(rctx))
    for device in list(rctx.core.devices.all):
        if device != rctx.device:
            rctx.core.sessions.lock(device, "expired")


async def _bio_remove(rctx, args, secret):
    rctx.core.devices.forget_tokens(only=rctx.device)


async def _rename(rctx, args, secret):
    rctx.core.devices.get(args["device"])
    if not (label := clean_label(args["label"])):
        raise VpcError("bad_args", "The name is empty.")
    rctx.core.devices.change(args["device"], label=label)


async def _remove(rctx, args, secret):
    rctx.core.devices.remove(args["device"], "removed in the app", rctx.device)


async def _remove_browsers(rctx, args, secret):
    rctx.core.devices.remove_browsers(rctx.device)


async def _pair_code(rctx, args, secret):
    return rctx.reply(rctx.core.pairing.new_code())


async def _web_approve(rctx, args, secret):
    rctx.core.web.approve(args["number"], rctx.device, rctx.proof == "pin")


async def _web_door(rctx, args, secret):
    core = rctx.core
    if not args["open"]:
        core.web.close()
        return {"asking": False, "until": None}
    if not core.store.state["door"] and rctx.session.door != "tg":
        raise VpcError("refused", "He closed this door. It opens only in the app inside Telegram.")
    return core.web.allow()


async def _lock_all(rctx, args, secret):
    rctx.core.lock_all()


async def _off(rctx, args, secret):
    rctx.core.off()


async def _audit(rctx, args, secret):
    found = await asyncio.get_running_loop().run_in_executor(
        None, rctx.core.audit.rows, args.get("before"), args["limit"])
    return {**found, "rows": [{**row, "label": rctx.core.devices.label(row["device"])} for row in found["rows"]]}


async def _keep(rctx, args, secret):
    await rctx.core.changes.keep_it(args["id"], rctx.session.opened, rctx.opened_at, rctx.device)


async def _undo(rctx, args, secret):
    await rctx.core.changes.undo_it(args["id"], rctx.device)


async def _job_cancel(rctx, args, secret):
    await rctx.core.jobs.cancel(args["id"])


VERBS = {"auth.lock": _lock, "auth.pin.set": _pin_set, "auth.pin.change": _pin_change, "auth.bio.remove": _bio_remove,
         "vpc.devices.rename": _rename, "vpc.devices.remove": _remove, "vpc.devices.remove_browsers": _remove_browsers,
         "vpc.pair.code": _pair_code, "vpc.web.approve": _web_approve, "vpc.web.door": _web_door,
         "vpc.lock_all": _lock_all, "vpc.off": _off, "vpc.audit": _audit, "change.keep_root": _keep,
         "change.undo_root": _undo, "job.cancel_root": _job_cancel}
