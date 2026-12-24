def sub(p, pairs):
    s=open(p).read()
    for a,b in pairs:
        assert a in s, (p, a[:80])
        s=s.replace(a,b)
    open(p,'w').write(s)
sub('src/walls.py',[('integers(0, 6, (256, 256))','integers(0, 5, (256, 256))')])
sub('tokens.css',[("--trace: rgb(244 244 245 / 0.94);","--trace: rgb(244 244 245 / 0.975);"),("--hint: #5c5f64;","--hint: #54575c;"),
 ("\n@media (prefers-color-scheme: dark) {","""
/* Inside a PC nothing takes a colour from pcs.json any more: the sign, the shape of the sign and the name say which one it is. */
[data-pc] {
  --fill: var(--text);
  --on-fill: var(--page);
  --line: var(--text);
  --rail-color: transparent;
  --tint: var(--soft);                                        /* a button that leads into this PC */
  --tint-on: var(--pressed);                                  /* a quick switch that is on */
}

@media (prefers-color-scheme: dark) {""")])
sub('src/w.css',[("--kb: #151617; --kb-ink: #e9eaeb; --kb-key: #333537; --kb-dark: #232527; --kb-go: #4a4d51;","--kb: light-dark(#dcdee0, #151617); --kb-ink: var(--text); --kb-key: light-dark(#fff, #333537); --kb-dark: light-dark(#c4c7cb, #232527); --kb-go: light-dark(#a9adb2, #4a4d51);"),("--on-accent: #e9eaeb;","--on-accent: var(--text);")])
sub('src/w-more.css',[
 (".w .set .off, .w .set .off .hint { color: color-mix(in srgb, var(--hint) 78%, var(--page)); }",".w .set .lacks { color: var(--hint); }"),
 ("color: var(--danger); font-weight: 600; text-align: center; } .w .hold i {","color: var(--text); font-weight: 600; text-align: center; } .w .hold i {"),
])
sub('src/w-more.mjs',[
 ("['Hotspot', 'Needs a cable', 'off']","['Hotspot', 'Needs a cable', 'lacks']"),
 ("${'<i class=\"on\"></i>'.repeat(4)}<i></i><i></i></p>","${'<i class=\"on\"></i>'.repeat(4)}</p>"),
 ("const course = (pc, seed, h) => `<div class=\"course\"><span class=\"grow\">CPU <span class=\"hint\">last 10 minutes</span></span><b>${pc.cpu} %</b><div style=\"height:${h}px\">${chart(wave(seed, 90, pc.cpu, 22), { w: 500, h, fill: false, dot: false })}</div></div>`;",
  "const course = (label, value, values, h) => `<div class=\"course\"><span class=\"grow\">${label} <span class=\"hint\">last 10 minutes</span></span><b>${value}</b><div style=\"height:${h}px\">${chart(values, { w: 500, h, fill: false, dot: false })}</div></div>`;\nconst cpu = (h) => course('CPU', `${PCS.mercy.cpu} %`, wave(1, 90, 12, 22), h);"),
 ("${course(PCS.mercy, 1, 72)}","${cpu(72)}"),
 ("<section class=\"pc\">${course(PCS.mercy, 1, 176)}${load()}</section>","<section class=\"pc\">${cpu(144)}<div class=\"next\">${course('Network', '2.1 MB/s', wave(7, 90, 26, 40), 144)}</div><ul class=\"table\">${num('Memory', '47 %')}${num('Graphics', '3 %')}${num('Temperature', '41 °C')}${num('Disk', '700 GB free')}${num('Battery of the mouse', '80 %')}</ul></section>"),
 ("${val('Power mode', 'Balanced')}</ul>${volume}</section>","${val('Power mode', 'Balanced')}</ul>${volume}</section><section><h2>Needs a look</h2><ul class=\"rows\">${val('fwupd', 'service failed')}${val('snapd.apparmor', 'service failed')}</ul></section>"),
 ("${val('assist', 'working, 4 min')}${val('face_detect', 'waits for you')}</ul></section></aside>","${val('assist', 'working, 4 min')}${val('face_detect', 'waits for you')}</ul></section><section><h2>Activity</h2><ul class=\"rows\">${LATELY.filter((l) => l.pc === 'mercy').map((l) => `<li><span class=\"cut grow\">${l.what}</span><span class=\"end mono\">${l.at}</span></li>`).join('')}</ul></section></aside>"),
 ("import { PCS, RUNNING, wave }","import { LATELY, PCS, RUNNING, wave }"),
])
s=open('src/w-more.css').read().rstrip('\n')+"\n.w .next { margin-top: 28px; }\n"
open('src/w-more.css','w').write(s)
