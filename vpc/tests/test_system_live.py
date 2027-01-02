"""The figures of `live` and the graphics units, from trees that look like /proc and /sys."""
import asyncio
import types

import pytest

from vpc.agent.system import gpu, live, sysfs
from vpc.tests.data.system.fakes import Clock, FakeCtx, fake_nvml, tree

GB = 1024**3


def proc_files(busy: int, idle: int, read: int, written: int, rx: int, tx: int) -> dict:
    return {
        "proc/stat": f"cpu  {busy} 0 0 {idle} 0 0 0 0 0 0\n"
                     f"cpu0 {busy} 0 0 0 0 0 0 0 0 0\ncpu1 0 0 0 {idle} 0 0 0 0 0 0\n",
        "proc/loadavg": "1.50 2.00 2.50 1/200 999\n",
        "proc/meminfo": "MemTotal:       31457280 kB\nMemFree:  100 kB\nMemAvailable:   16777216 kB\n"
                        "SwapTotal:  4194304 kB\nSwapFree:   3145728 kB\n",
        "proc/pressure/memory": "some avg10=0.34 avg60=0.77 avg300=0.69 total=1\nfull avg10=0.00 total=1\n",
        "proc/uptime": "86400.55 1000.00\n",
        "proc/diskstats": f" 259 0 nvme0n1 10 0 {read} 0 5 0 {written} 0 0 0 0\n"
                          f" 259 1 nvme0n1p1 10 0 999999 0 5 0 999999 0 0 0 0\n"
                          "   7 0 loop0 1 0 5000 0 1 0 5000 0 0 0 0\n",
        "sys/block/nvme0n1/device/x": "",
        "sys/block/loop0/x": "",
        "sys/class/net/wlp1/device/x": "",
        "sys/class/net/docker0/x": "",
        "proc/net/dev": "Inter-|   Receive    |  Transmit\n face |bytes packets errs drop\n"
                        f"  wlp1: {rx} 1 0 0 0 0 0 0 {tx} 1 0 0 0 0 0 0\n"
                        "docker0: 99999999 1 0 0 0 0 0 0 99999999 1 0 0 0 0 0 0\n",
        "sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq": "3000000\n",
        "sys/devices/system/cpu/cpu1/cpufreq/scaling_cur_freq": "4000000\n",
        "sys/class/hwmon/hwmon3/name": "k10temp\n",
        "sys/class/hwmon/hwmon3/temp1_input": "41500\n",
        "sys/class/hwmon/hwmon3/temp1_label": "Tctl\n",
    }


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setattr(sysfs, "PROC", str(tmp_path / "proc"))
    monkeypatch.setattr(sysfs, "SYS", str(tmp_path / "sys"))
    monkeypatch.setattr(gpu, "nvidia", lambda: [])
    clock = Clock()
    monkeypatch.setattr(live, "SAMPLER", live.sampler(clock, clock.sleep))
    tree(tmp_path, proc_files(100, 100, 1000, 2000, 5000, 7000))
    return types.SimpleNamespace(root=tmp_path, clock=clock)


def later(box, seconds, busy, idle, read, written, rx, tx):
    box.clock.now += seconds
    tree(box.root, proc_files(busy, idle, read, written, rx, tx))


def test_the_first_reading_takes_two_samples_a_second_apart_and_gives_the_load_of_now(box, monkeypatch):
    def sleep(seconds):
        box.clock.sleep(seconds)
        tree(box.root, proc_files(200, 200, 1000 + 2048, 2000 + 4096, 5000 + 1000, 7000 + 3000))
    monkeypatch.setattr(live, "SAMPLER", live.sampler(box.clock, sleep))
    data = asyncio.run(live.topic(FakeCtx(), {}))
    assert box.clock.slept == [1.0]
    assert data["cpu"]["pct"] == 50.0                      # 100 busy of 200
    assert data["cpu"]["cores"] == [100.0, 0.0]
    assert data["disk"] == {"read_bps": 2048 * 512, "write_bps": 4096 * 512}       # one disk; no partition, no loop
    assert data["net"] == {"rx_bps": 1000, "tx_bps": 3000}                          # not docker0
    assert data["cpu"]["load"] == [1.5, 2.0, 2.5]
    assert data["cpu"]["mhz"] == 3500
    assert data["cpu"]["temp_c"] == 41.5
    assert data["mem"] == {"total": 30 * GB, "used": 14 * GB, "swap_total": 4 * GB, "swap_used": GB, "pressure": 0.34}
    assert data["uptime_s"] == 86400
    assert data["gpu"] == []


def test_two_hours_after_the_last_reading_it_measures_again_not_the_average(box):
    live.read()
    later(box, 2.0, 200, 200, 1000, 2000, 5000, 7000)
    assert live.read()["cpu"]["pct"] == 50.0
    later(box, 7200, 10_000_200, 200, 1000, 2000, 5000, 7000)          # two hours of 100 % in between
    box.clock.slept.clear()

    def sleep(seconds):
        box.clock.sleep(seconds)
        tree(box.root, proc_files(10_000_200, 400, 1000, 2000, 5000, 7000))
    live.SAMPLER.sleep = sleep
    assert live.read()["cpu"]["pct"] == 0.0                              # idle now, whatever was before
    assert box.clock.slept == [1.0]


def test_two_who_ask_at_the_same_moment_get_the_same_figures_and_no_rate_over_a_blink(box):
    later(box, 2, 200, 200, 1000, 2000, 5000, 7000)
    first = live.read()
    later(box, 0.01, 205, 200, 1000, 2000, 5000, 7000)
    assert live.read()["cpu"] == first["cpu"]


def test_a_missing_file_costs_its_figure_and_nothing_else(box):
    (box.root / "proc/pressure/memory").unlink()
    (box.root / "sys/class/hwmon/hwmon3/temp1_input").unlink()
    data = live.read()
    assert data["mem"]["pressure"] is None and data["cpu"]["temp_c"] is None and data["mem"]["total"] == 30 * GB


# the graphics units

def test_nvidia_cards_are_read_with_their_programs_one_row_a_pid(tmp_path, monkeypatch):
    monkeypatch.setattr(sysfs, "PROC", str(tree(tmp_path, {"7/comm": "python\n"})))
    cards = [{"name": "RTX 3050", "util": 12, "mem": (6 * GB, GB), "temp": 46, "mw": 23330, "fan": 31,
              "compute": [(7, 100)], "graphics": [(7, 300), (8, 2**64 - 1)]},
             {"name": "A2", "util": 90, "mem": (16 * GB, 2 * GB), "temp": 70, "mw": 60000}]
    nvml = gpu.Nvml(load=lambda: fake_nvml(cards), clock=lambda: 0.0)
    first, second = nvml.read()
    assert first == {"name": "RTX 3050", "util": 12, "mem_used": GB, "mem_total": 6 * GB, "temp_c": 46, "watts": 23.3,
                     "fan_pct": 31, "procs": [{"pid": 7, "name": "python", "mem": 300},
                                              {"pid": 8, "name": "?", "mem": None}]}
    assert second["fan_pct"] is None and second["name"] == "A2" and second["procs"] == []
    assert nvml.names() == ["RTX 3050", "A2"]


def test_a_driver_that_does_not_load_leaves_the_rest_alone():
    calls = []

    def broken():
        calls.append(1)
        raise OSError("no such library")
    clock = Clock()
    nvml = gpu.Nvml(load=broken, clock=clock)
    assert nvml.read() == [] and nvml.read() == []
    assert len(calls) == 1                                      # not tried again at every second
    clock.now += 120
    nvml.read()
    assert len(calls) == 2


def test_an_amd_unit_comes_from_sysfs_whatever_its_card_number_is(tmp_path, monkeypatch):
    monkeypatch.setattr(sysfs, "SYS", str(tmp_path))
    tree(tmp_path, {
        "class/drm/card1/device/vendor": "0x10de\n",
        "class/drm/card7/device/vendor": "0x1002\n",
        "class/drm/card7/device/gpu_busy_percent": "3\n",
        "class/drm/card7/device/mem_info_vram_used": "838860800\n",
        "class/drm/card7/device/mem_info_vram_total": "2147483648\n",
        "class/drm/card7/device/hwmon/hwmon5/temp1_input": "38000\n",
        "class/drm/card7/device/hwmon/hwmon5/power1_input": "12000000\n",
        "class/drm/card7-DP-1/x": "",
    })
    assert gpu.amd() == [{"name": "AMD Radeon graphics", "util": 3, "mem_used": 838860800, "mem_total": 2147483648,
                          "temp_c": 38.0, "watts": 12.0, "fan_pct": None}]


def test_a_unit_that_no_library_names_is_named_by_lspci_and_that_is_asked_once(tmp_path, monkeypatch):
    def broken():
        raise OSError("no such library")

    def run(argv, **_):
        asked.append(argv)
        return types.SimpleNamespace(stdout="00:02.0 VGA compatible controller: Intel UHD Graphics 620 (rev 07)\n"
                                            "00:14.0 USB controller: Intel USB 3.0\n"
                                            "00:03.0 3D controller: Red Hat, Inc. Virtio 1.0 GPU\n"
                                            "00:04.0 Display controller: Matrox G200\n")
    asked: list = []
    monkeypatch.setattr(sysfs, "SYS", str(tmp_path))
    monkeypatch.setattr(gpu, "NVML", gpu.Nvml(load=broken))
    monkeypatch.setattr(gpu, "subprocess", types.SimpleNamespace(run=run, SubprocessError=OSError))
    gpu._pci.cache_clear()
    assert gpu.names() == gpu.names() == ["Intel UHD Graphics 620", "Red Hat, Inc. Virtio 1.0 GPU", "Matrox G200"]
    assert asked == [["lspci"]]                                 # once: the topic identity is read every 20 s
    tree(tmp_path, {"class/drm/card0/device/vendor": "0x1002\n"})
    assert gpu.names() == ["AMD Radeon graphics"]


def test_an_lspci_that_ended_with_an_error_is_asked_again(tmp_path, monkeypatch):
    def broken():
        raise OSError("no such library")

    lspci = tmp_path / "lspci"
    lspci.write_text("#!/bin/sh\nexit 1\n")
    lspci.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr(sysfs, "SYS", str(tmp_path))
    monkeypatch.setattr(gpu, "NVML", gpu.Nvml(load=broken))
    gpu._pci.cache_clear()
    assert gpu.names() == []
    lspci.write_text("#!/bin/sh\necho '00:02.0 VGA compatible controller: Intel Arc'\n")
    assert gpu.names() == ["Intel Arc"]
    gpu._pci.cache_clear()                                      # what another test would read otherwise


def a_card(**more) -> dict:
    return {"name": "A2", "util": 1, "mem": (GB, 0), "temp": 40, "mw": 1000, "compute": [(7, 100)]} | more


def test_the_programs_of_a_card_are_asked_every_four_seconds(tmp_path, monkeypatch):
    monkeypatch.setattr(sysfs, "PROC", str(tmp_path))
    cards, clock = [a_card()], Clock()
    nvml = gpu.Nvml(load=lambda: fake_nvml(cards), clock=clock)
    assert nvml.read()[0]["procs"][0]["mem"] == 100
    cards[0].update(compute=[(7, 500)], util=80)
    clock.now += 1
    [card] = nvml.read()
    assert card["util"] == 80 and card["procs"][0]["mem"] == 100    # the load each second, the list of programs not
    clock.now += 4
    assert nvml.read()[0]["procs"][0]["mem"] == 500


def test_a_card_with_more_programs_than_a_first_guess_lists_them_all(tmp_path, monkeypatch):
    monkeypatch.setattr(sysfs, "PROC", str(tmp_path))
    cards = [a_card(compute=[(pid, pid) for pid in range(1, 101)])]
    [card] = gpu.Nvml(load=lambda: fake_nvml(cards), clock=lambda: 0.0).read()
    assert len(card["procs"]) == 100


@pytest.mark.parametrize("older", ["_v2", None])
def test_an_older_driver_costs_the_list_of_programs_at_most(tmp_path, monkeypatch, older):
    monkeypatch.setattr(sysfs, "PROC", str(tmp_path))
    lib = fake_nvml([a_card()])
    for kind in ("Compute", "Graphics"):
        call = lib.__dict__.pop(f"nvmlDeviceGet{kind}RunningProcesses_v3")
        if older:
            lib.__dict__[f"nvmlDeviceGet{kind}RunningProcesses{older}"] = call
    [card] = gpu.Nvml(load=lambda: lib, clock=lambda: 0.0).read()
    assert card["util"] == 1 and [p["pid"] for p in card["procs"]] == ([7] if older else [])


def test_the_clock_speed_of_the_cores_is_read_every_four_seconds(box, monkeypatch):
    monkeypatch.setattr(live, "time", types.SimpleNamespace(monotonic=box.clock), raising=False)
    assert live.read()["cpu"]["mhz"] == 3500
    tree(box.root, {"sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq": "1000000\n",
                    "sys/devices/system/cpu/cpu1/cpufreq/scaling_cur_freq": "1000000\n"})
    box.clock.now += 1
    assert live.read()["cpu"]["mhz"] == 3500
    box.clock.now += 4
    assert live.read()["cpu"]["mhz"] == 1000
