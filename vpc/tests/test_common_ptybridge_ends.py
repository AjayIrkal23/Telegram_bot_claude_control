"""The terminal bridge when something around it breaks: it ends visibly, and nothing is left behind."""
import asyncio

from test_common_ptybridge import ENV, program, scenario, until

from vpc.common.ptybridge import Viewer


def test_keys_that_nothing_reads_end_the_viewer_instead_of_piling_up():
    async def then(viewer, seen):
        await until(lambda: b"up" in seen.data)
        for _ in range(4 * 1024 // 64 + 2):                       # a little more than 4 MiB
            viewer.write(b"k" * 65536)
        assert viewer.closed.is_set()

    scenario('os.write(1, b"up"); time.sleep(20)', then)


def test_a_viewer_whose_output_cannot_be_handed_on_ends():
    async def run():
        asyncio.get_running_loop().set_exception_handler(lambda loop, context: told.append(context["exception"]))

        def broken(data):
            raise ConnectionResetError("the app is gone")
        viewer = Viewer(program('os.write(1, b"up"); time.sleep(20)'), ENV, 80, 24, broken)
        await asyncio.wait_for(viewer.closed.wait(), 10)
        await until(lambda: viewer.proc.poll() is not None)

    told: list = []
    asyncio.run(run())
    assert [type(error) for error in told] == [ConnectionResetError]


def test_a_program_that_is_not_there_says_so_in_the_terminal():
    async def run():
        seen = bytearray()
        viewer = Viewer(["/no/such/program"], ENV, 80, 24, seen.extend)
        await asyncio.wait_for(viewer.closed.wait(), 10)
        return bytes(seen)

    assert b"/no/such/program" in asyncio.run(run())
