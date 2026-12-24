# Read-only capture/encode trial for girni. No frame is written to disk. Args: variant names, or "frame".
import collections, json, os, re, resource, subprocess, sys, threading, time

import gi
gi.require_version("Gst", "1.0"); gi.require_version("GstVideo", "1.0")
from gi.repository import GLib, Gst, GstVideo

Gst.init(None)
DEV = 1  # CUDA device 1 (with CUDA_DEVICE_ORDER=PCI_BUS_ID: the first A2, idle)


def monitors():
    out = subprocess.check_output(["xrandr", "--listmonitors"], text=True)
    pat = r"^\s*\d+:\s+\+(\*?)(\S+)\s+(\d+)/\d+x(\d+)/\d+\+(\d+)\+(\d+)"
    return [dict(primary=bool(p), name=n, w=int(w), h=int(h), x=int(x), y=int(y))
            for p, n, w, h, x, y in re.findall(pat, out, re.M)]


def one_frame(label, coords):
    import numpy as np
    p = Gst.parse_launch(f"ximagesrc num-buffers=1 use-damage=false {coords} ! video/x-raw,format=BGRx ! appsink name=s sync=false")
    p.set_state(Gst.State.PLAYING)
    s = p.get_by_name("s").emit("pull-sample")
    c = s.get_caps().get_structure(0); w, h = c.get_value("width"), c.get_value("height")
    buf = s.get_buffer()
    a = np.frombuffer(buf.extract_dup(0, buf.get_size()), np.uint8).reshape(h, w, 4)[:, :, :3]
    p.set_state(Gst.State.NULL)

    def st(r):
        sub = r[::8, ::8].reshape(-1, 3)
        return dict(mean=round(float(r.mean()), 1), black_pct=round(float((r.max(axis=2) == 0).mean() * 100), 1),
                    colours=int(len(np.unique(sub, axis=0))))
    res = dict(label=label, width=w, height=h, bytes=buf.get_size(), all=st(a))
    if w > 1920:
        res["right_of_1920"] = st(a[:, 1920:])
    print(json.dumps(res), flush=True)


def proc_cpu(name):
    pid = subprocess.check_output(["pgrep", "-x", name], text=True).split()[0]
    f = open(f"/proc/{pid}/stat").read().rsplit(") ", 1)[1].split()
    return (int(f[11]) + int(f[12])) / os.sysconf("SC_CLK_TCK")


def nals(b):
    for m in re.finditer(b"\x00\x00\x01", b):
        i = m.end()
        if i < len(b):
            yield b[i] & 0x1F, i


class GpuSampler(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True); self.rows = []; self.stop = False

    def run(self):
        while not self.stop:
            out = subprocess.run(["nvidia-smi", "--query-gpu=index,utilization.encoder,utilization.gpu,encoder.stats.sessionCount,encoder.stats.averageLatency,memory.used",
                                  "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout
            self.rows += [[x.strip() for x in ln.split(",")] for ln in out.strip().splitlines()]
            time.sleep(0.8)

    def summary(self):
        res = {}
        for idx in sorted({r[0] for r in self.rows}):
            rs = [r for r in self.rows if r[0] == idx]
            num = lambda k: [float(r[k]) for r in rs if r[k].replace(".", "").isdigit()]
            avg = lambda k: round(sum(num(k)) / len(num(k)), 1) if num(k) else None
            res["gpu" + idx] = dict(enc_pct=avg(1), gpu_pct=avg(2), sessions=max(num(3) or [0]), lat_us=avg(4), mem_mib=max(num(5) or [0]))
        return res


def bench(name, desc, secs=10.0, force_kf=True):
    time.sleep(1)
    try:
        p = Gst.parse_launch(desc + " ! appsink name=out emit-signals=true sync=false max-buffers=4")
    except GLib.Error as e:
        print(json.dumps(dict(name=name, error=str(e)[:200]))); return
    src = p.get_by_name("src"); sink = p.get_by_name("out")
    raw = name.startswith("capture")
    t_in, st = collections.deque(), dict(n=0, bytes=0, kf=0, kf_without_ps=0, lat=[], t0=None, codec=None, forced=None, kf_ms=None, max_frame=0)
    loop = GLib.MainLoop()

    def probe(_pad, info):
        t_in.append(time.monotonic()); return Gst.PadProbeReturn.OK
    src.get_static_pad("src").add_probe(Gst.PadProbeType.BUFFER, probe)

    def on_sample(s):
        buf = s.emit("pull-sample").get_buffer(); now = time.monotonic()
        key = not buf.has_flags(Gst.BufferFlags.DELTA_UNIT)
        t = t_in.popleft() if t_in else None  # no B-frames: out order is in order
        if st.get("end"):
            return Gst.FlowReturn.OK
        st.setdefault("first", now)
        if now - st["first"] < 1.0:
            return Gst.FlowReturn.OK
        if st["t0"] is None:
            ru = resource.getrusage(resource.RUSAGE_SELF); st["t0"], st["cpu0"] = now, ru.ru_utime + ru.ru_stime
            st["xorg0"], st["shell0"] = proc_cpu("Xorg"), proc_cpu("gnome-shell")
        st["n"] += 1; size = buf.get_size(); st["bytes"] += size; st["max_frame"] = max(st["max_frame"], size)
        if t:
            st["lat"].append((now - t) * 1000)
        h264 = "h264" in desc
        if h264:
            data = buf.extract_dup(0, size); types = [t for t, _ in nals(data)]
            st["nondelta_not_idr"] = st.get("nondelta_not_idr", 0) + (key and 5 not in types)
            key = 5 in types
        if key and not raw:
            st["kf"] += 1
            if h264:
                if 7 not in types or 8 not in types:
                    st["kf_without_ps"] += 1
                if st["codec"] is None:
                    for t, i in nals(data):
                        if t == 7:
                            st["codec"] = "avc1.%02X%02X%02X" % (data[i + 1], data[i + 2], data[i + 3]); break
            if st["forced"] and st["kf_ms"] is None and now > st["forced"]:
                st["kf_ms"] = round((now - st["forced"]) * 1000, 1)
        if now - st["t0"] >= secs:
            st["end"] = now
            loop.quit()
        return Gst.FlowReturn.OK
    sink.connect("new-sample", on_sample)

    def force():
        st["forced"] = time.monotonic()
        sink.send_event(GstVideo.video_event_new_upstream_force_key_unit(Gst.CLOCK_TIME_NONE, True, 1))
        return False
    bus = p.get_bus(); bus.add_signal_watch()
    bus.connect("message::error", lambda _b, m: (st.__setitem__("error", str(m.parse_error())[:300]), loop.quit()))
    gpu = GpuSampler(); gpu.start()
    t_start = time.monotonic()
    p.set_state(Gst.State.PLAYING)
    if name.endswith("ratechange"):
        def lower():
            st["mark"] = (time.monotonic(), st["bytes"]); p.get_by_name("enc").set_property("bitrate", 1500); return False
        GLib.timeout_add(6000, lower)
    if force_kf:
        GLib.timeout_add(6500, force)
    GLib.timeout_add(int((secs + 15) * 1000), loop.quit)
    loop.run()
    ru = resource.getrusage(resource.RUSAGE_SELF)
    wall = (st.get("end", time.monotonic()) - st["t0"]) if st["t0"] else 0
    xorg = round((proc_cpu("Xorg") - st["xorg0"]) / wall, 2) if wall else None
    shell = round((proc_cpu("gnome-shell") - st["shell0"]) / wall, 2) if wall else None
    gpu.stop = True; gpu.join(timeout=3)
    p.set_state(Gst.State.NULL)
    if not st["n"]:
        print(json.dumps(dict(name=name, error=st.get("error", "no samples")))); return
    lat = sorted(st["lat"]) or [0]
    extra = {}
    if "mark" in st:
        t_m, b_m = st["mark"]
        extra = dict(mbit_before=round(b_m * 8 / (t_m - st["t0"]) / 1e6, 2), mbit_after=round((st["bytes"] - b_m) * 8 / (st["end"] - t_m) / 1e6, 2))
    print(json.dumps(dict(**extra, first_frame_ms=round((st["first"] - t_start) * 1000), name=name, secs=round(wall, 2),
                          frames=st["n"], fps=round(st["n"] / wall, 1), bytes_per_s=int(st["bytes"] / wall),
                          mbit_s=round(st["bytes"] * 8 / wall / 1e6, 2), max_frame_kb=round(st["max_frame"] / 1024, 1),
                          cpu_cores=round((ru.ru_utime + ru.ru_stime - st["cpu0"]) / wall, 2), xorg_cores=xorg, shell_cores=shell,
                          lat_ms_p50=round(lat[len(lat) // 2], 1), lat_ms_p95=round(lat[int(len(lat) * .95)], 1),
                          idr=st["kf"], idr_without_sps_pps=st["kf_without_ps"], nondelta_not_idr=st.get("nondelta_not_idr"),
                          forced_kf_ms=st["kf_ms"], codec=st["codec"], maxrss_mb=ru.ru_maxrss // 1024, gpu=gpu.summary(),
                          **({"error": st["error"]} if "error" in st else {}))), flush=True)


mons = monitors(); print("monitors:", json.dumps(mons))
m = next((x for x in mons if x["primary"]), mons[0])
XY = f"startx={m['x']} starty={m['y']} endx={m['x'] + m['w'] - 1} endy={m['y'] + m['h'] - 1}"

which = sys.argv[1:]
if "frame" in which:
    one_frame("whole root window (no coords)", "")
    one_frame("monitor " + m["name"], XY)
    sys.exit(0)


def cap(fps=30):
    return f"ximagesrc name=src use-damage=false show-pointer=true {XY} ! video/x-raw,framerate={fps}/1"


def synth(pattern, extra=""):
    return f"videotestsrc name=src is-live=true pattern={pattern} {extra} ! video/x-raw,format=BGRx,width=1920,height=1080,framerate=30/1"


CUDA = f"cudaupload cuda-device-id={DEV} ! cudaconvert cuda-device-id={DEV} ! video/x-raw(memory:CUDAMemory),format=NV12"
NVE = f"nvh264device{DEV}enc preset=low-latency-hq zerolatency=true"
NV = f"{NVE} rc-mode=cbr bitrate=6000 gop-size=60"
BGRA = "videoconvert ! video/x-raw,format=BGRA"
I420 = "videoconvert n-threads=2 ! video/x-raw,format=I420"
SCALE720 = "videoscale n-threads=2 ! video/x-raw,width=1280,height=720"
TAIL = "h264parse config-interval=-1 ! video/x-h264,stream-format=byte-stream,alignment=au"
HI = "video/x-h264,profile=high"
CB = "video/x-h264,profile=constrained-baseline"
X = lambda preset: f"{I420} ! x264enc tune=zerolatency speed-preset={preset} bitrate=6000 key-int-max=60 threads=4"
XQ = "x264enc tune=zerolatency speed-preset=veryfast pass=qual quantizer=23 bitrate=8000 threads=4"
SCROLL = synth("smpte", "horizontal-speed=8")
VP8 = "vp8enc deadline=1 cpu-used=8 threads=4 end-usage=cbr target-bitrate=3000000 keyframe-max-dist=1800 lag-in-frames=0"

VARIANTS = {
    "capture_only": f"{cap()}",
    "nv_bgra_direct": f"{cap()} ! {BGRA} ! {NV} ! {HI} ! {TAIL}",
    "nv_bgra_longgop": f"{cap()} ! {BGRA} ! {NVE} rc-mode=cbr bitrate=6000 gop-size=-1 ! {HI} ! {TAIL}",
    "nv_bgra_direct_720p": f"{cap()} ! {SCALE720} ! {BGRA} ! {NV} ! {HI} ! {TAIL}",
    "nv_cuda_cbr": f"{cap()} ! {CUDA} ! {NV} ! {HI} ! {TAIL}",
    "nv_cuda_vbr": f"{cap()} ! {CUDA} ! {NVE} rc-mode=vbr bitrate=3000 max-bitrate=8000 gop-size=60 ! {HI} ! {TAIL}",
    "nv_cuda_60fps": f"{cap(60)} ! {CUDA} ! {NV} ! {HI} ! {TAIL}",
    "nv_cuda_usedamage": f"ximagesrc name=src use-damage=true show-pointer=true {XY} ! video/x-raw,framerate=30/1 ! {CUDA} ! {NV} ! {HI} ! {TAIL}",
    "nv_cpuconvert_cbr": f"{cap()} ! videoconvert n-threads=2 ! video/x-raw,format=NV12 ! {NV} ! {HI} ! {TAIL}",
    "x264_ultrafast": f"{cap()} ! {X('ultrafast')} ! {CB} ! {TAIL}",
    "x264_veryfast": f"{cap()} ! {X('veryfast')} ! {HI} ! {TAIL}",
    "x264_qual_longgop": f"{cap()} ! {I420} ! {XQ} key-int-max=1800 option-string=scenecut=0 ! {HI} ! {TAIL}",
    "nv_scroll": f"{SCROLL} ! {CUDA} ! {NV} ! {HI} ! {TAIL}",
    "nv_snow": f"{synth('snow')} ! {CUDA} ! {NV} ! {HI} ! {TAIL}",
    "nv_snow_ratechange": f"{synth('snow')} ! {CUDA} ! nvh264device{DEV}enc name=enc preset=low-latency-hq rc-mode=cbr bitrate=6000 gop-size=60 zerolatency=true ! {HI} ! {TAIL}",
    "x264_veryfast_scroll": f"{SCROLL} ! {X('veryfast')} ! {HI} ! {TAIL}",
    "x264_noscenecut_scroll": f"{SCROLL} ! {X('veryfast')} option-string=scenecut=0 ! {HI} ! {TAIL}",
    "x264_veryfast_snow": f"{synth('snow')} ! {X('veryfast')} ! {HI} ! {TAIL}",
    "vp8_1080p": f"{cap()} ! {I420} ! {VP8}",
    "vp8_720p": f"{cap()} ! {SCALE720} ! {I420} ! {VP8}",
    "vp8_scroll": f"{SCROLL} ! {I420} ! {VP8}",
    "cpujpeg_10fps": f"{cap(10)} ! {I420} ! jpegenc quality=75",
    "jpeg_720p_q60_10fps": f"{cap(10)} ! {SCALE720} ! {I420} ! jpegenc quality=60",
}
for key in which:
    bench(key, VARIANTS[key], force_kf=not key.startswith(("capture", "cpujpeg", "jpeg")))
