"""Installing: the only page that wears the company's blue in full. The iPhone gets its steps by hand, because Safari has no button for it."""
import subprocess

from kit import button, icon, logo, page, system_bar

QR = """const q=require('/home/mercy/.cache/bot-next/vpc/web/node_modules/qrcode-generator');const c=q(0,'M');c.addData('https://pc.docketrun.in/');c.make();
const n=c.getModuleCount();let d='';for(let y=0;y<n;y++)for(let x=0;x<n;x++)if(c.isDark(y,x))d+=`M${x} ${y}h1v1h-1z`;console.log(n+' '+d)"""
FACTS = [("arrows-maximize", "Full screen, with its own icon"), ("bell-ringing", "Tells you when a job has ended, also when it is closed"), ("plug-connected", "This {device} stays connected, nothing to type again")]
STEPS = [("share-2", "Tap <b>Share</b> in Safari"), ("square-plus", "Tap <b>Add to Home Screen</b>, leave <b>Open as Web App</b> on"), ("", "Open <b>Assist</b> from the Home Screen and connect it there: it has a key of its own")]


def qr() -> str:
    size, path = subprocess.run(["node", "-e", QR], check=True, capture_output=True, text=True).stdout.split(" ", 1)
    return f'<svg class="qr" viewBox="-2 -2 {int(size) + 4} {int(size) + 4}" width="148" height="148" role="img" aria-label="Code that opens pc.docketrun.in"><path fill="#fff" d="M-2-2h{int(size) + 4}v{int(size) + 4}h-{int(size) + 4}z"/><path fill="#0B1A3F" shape-rendering="crispEdges" d="{path.strip()}"/></svg>'


def build() -> dict[str, str]:
    facts = "".join(f'<li>{icon(sign, 24)}<span class="phone-only">{text.format(device="phone")}</span><span class="desk-only">{text.format(device="computer")}</span></li>' for sign, text in FACTS)
    show = f"""<div class="show"><div class="sign">{logo(68)}<p>Docketrun <br>Assist</p></div>
<figure class="views"><img class="wide" src="../assets/home-desk.webp" alt="Assist on a computer: both PCs side by side"><img class="tall" src="../assets/home-phone.webp" alt="Assist on a phone"></figure></div>"""
    install = f"""<main class="install">{system_bar()}{show}
<section class="offer"><h1><span class="phone-only">Put Assist on this phone</span><span class="desk-only">Put Assist on this computer</span></h1><ul class="facts">{facts}</ul>
<div class="choose">{button("Install", "download", "brand")}{button("Not now")}</div>
<aside class="phone desk-only">{qr()}<p><b>On your phone too</b>Point its camera here, then tap Install there.</p></aside></section></main>"""
    steps = "".join(f'<li><i>{icon(sign, 26) if sign else logo(26)}</i><p>{text}</p></li>' for sign, text in STEPS)
    iphone = f"""<main class="install steps">{system_bar()}{show}
<section class="offer"><h1>Put Assist on this iPhone</h1><ol>{steps}</ol><div class="choose">{button("Not now")}</div></section></main>"""
    return {"install": page("Install Docketrun Assist", install, "install"), "install-iphone": page("Install Docketrun Assist", iphone, "install")}
