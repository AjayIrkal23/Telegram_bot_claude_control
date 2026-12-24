import re
def sub(p, pairs):
    s=open(p).read()
    for a,b in pairs:
        assert a in s, (p, a[:80])
        s=s.replace(a,b)
    open(p,'w').write(s)
sub('src/shell.mjs',[('class="w"','class="hi"'),])
sub('src/base.css',[('.tl .w { color','.tl .hi { color')])
# hanging second line in the editor
sub('src/shell.mjs',[("return `<div class=\"cl${n === current ? ' cur' : ''}${changed.includes(n) ? ' chg' : ''}\"><i>${n}</i><code>${text || ' '}</code></div>`;",
 "const deep = text.length - text.trimStart().length;\n    return `<div class=\"cl${n === current ? ' cur' : ''}${changed.includes(n) ? ' chg' : ''}\"><i>${n}</i><code style=\"--deep:${deep}ch\">${text || ' '}</code></div>`;")])
sub('tokens.css',[
 ("--trace: rgb(244 244 245 / 0.9);","--trace: rgb(244 244 245 / 0.94);"),("--trace: rgb(23 24 26 / 0.86);","--trace: rgb(23 24 26 / 0.92);"),
 ("--trace-picture: url('/icons/trace.webp');\n  --ground: linear-gradient(var(--trace), var(--trace)), var(--trace-picture) center / cover var(--page);",
  "--trace-picture: url('/icons/trace.webp');\n  --grain-picture: url('/icons/grain.png');                   /* 8 bits are too few for so slow a run of grey: without it bars show */\n  --ground: var(--grain-picture) 0 0 / 64px, linear-gradient(var(--trace), var(--trace)), var(--trace-picture) center / cover var(--page);")])
sub('src/w.css',[
 (":root { --trace-picture: url(../assets/trace.webp); }",":root { --trace-picture: url(../assets/trace.webp); --grain-picture: url(../assets/grain.png); }"),
 (".w .figs { display: grid; grid-template-columns: 1fr 96px 112px; } .w .figs > * { height: 28px; line-height: 28px; } .w .figs span { text-align: right; } .w .figs h2, .w .figs .h { height: 20px; line-height: 20px; font-size: 13px; color: var(--hint); }\n.w .figs span:not(.h) { font-family: var(--mono); font-size: 15px; }",
  ".w .figs { display: grid; grid-template-columns: 1fr 1fr; column-gap: 16px; } .w .figs > * { display: flex; justify-content: space-between; align-items: center; height: 40px; } .w .figs > :nth-child(even) { justify-content: flex-end; } .w .figs h2, .w .figs .h { height: 20px; }\n.w .figs .mono { font-size: 15px; }"),
 (".w .files span, .w .files em { flex: none;",".w .files b { font-weight: 400; } .w .files span:not(.grow), .w .files em { flex: none;"),
 (".w .files span { width: 56px; }",".w .files span:not(.grow) { width: 58px; }"),
 (".w .page .cl code { white-space: pre-wrap; padding-right: 8px; overflow-wrap: anywhere; }",".w .page .cl code { white-space: pre-wrap; padding: 0 8px 0 calc(var(--deep) + 4ch); text-indent: calc(-4ch - var(--deep)); overflow-wrap: anywhere; }"),
 (".w .page { flex: 1; min-height: 0; overflow: hidden; padding: 4px 0;",".w .page { flex: 1; min-height: 0; overflow: hidden; padding: 4px 0 0; margin-bottom: 0;"),
 (".w .top .name .hint { font-size: 15px; }",".w .top .name .hint { font-size: 15px; } .w .which { display: flex; align-items: center; gap: 2px; height: 44px; padding: 0 8px 0 4px; color: var(--hint); font-size: 15px; }"),
 ("--on-accent: var(--page);","--on-accent: #e9eaeb;"),("--kb-dark: #232527;","--kb-dark: #232527; --kb-go: #4a4d51;"),
])
sub('src/base.css',[(".os-row i.go { flex: 1.5; background: var(--accent);",".os-row i.go { flex: 1.5; background: var(--kb-go, var(--accent));")])
sub('src/w-phone.mjs',[
 ("const row = (label, a, b) => `<div>${label}</div><span>${a}</span><span>${b}</span>`;","const row = (label, a, b) => `<div>${label}<span class=\"mono\">${a}</span></div><div><span class=\"mono\">${b}</span></div>`;"),
 ('<section class="figs"><h2>Load</h2><span class="h">mercy</span><span class="h">girni</span>${row(\'CPU\', \'12 %\', \'34 %\')}${row(\'Memory\', \'14 of 30 GB\', \'71 of 125 GB\')}${row(\'Network\', \'2.1 MB/s\', \'11.4 MB/s\')}</section>',
  '<section class="figs"><h2 style="display:flex">Load<span>mercy</span></h2><h2 style="display:flex">girni</h2>${row(\'CPU\', \'12 %\', \'34 %\')}${row(\'Memory\', \'47 %\', \'57 %\')}${row(\'Network\', \'2.1 MB/s\', \'11.4 MB/s\')}</section>'),
 ("${name('mercy', '<span class=\"hint\">Samsung</span>')}${act('chevron-down', 'Another monitor')}","${name('mercy', `<button type=\"button\" class=\"which\" aria-label=\"Another monitor\">Samsung${ic('chevron-down')}</button>`)}"),
 ("f.size.replace(' files', '')","f.size.replace('files', 'items')"),
])
s=open('src/data.mjs').read()
s=s.replace("""  { icon: 'photo', name: 'gate5-map.png', size: '1.1 MB', at: '14 Oct 10:20' },
];""","""  { icon: 'photo', name: 'gate5-map.png', size: '1.1 MB', at: '14 Oct 10:20' },
  { icon: 'file-zip', name: 'september.zip', size: '16.9 GB', at: '1 Oct 08:09' },
  { icon: 'file-zip', name: 'august.zip', size: '17.1 GB', at: '1 Sep 08:11' },
  { icon: 'file-text', name: 'camera-serials.txt', size: '2 KB', at: '12 Aug 15:44' },
];""")
s=s.replace("""  { pc: 'mercy', icon: 'upload', what: '4 files uploaded to Downloads', by: 'Chrome', at: '11:05' },
];""","""  { pc: 'mercy', icon: 'upload', what: '4 files uploaded to Downloads', by: 'Chrome', at: '11:05' },
  { pc: 'mercy', icon: 'lock', what: 'Locked by itself', by: '', at: '10:32' },
  { pc: 'girni', icon: 'player-play', what: 'pm2-docketrun started', by: 'Chrome', at: '10:16' },
];""")
open('src/data.mjs','w').write(s)
sub('src/desks.mjs',[("const list = FILES.map(","const list = FILES.slice(0, 13).map(")])
sub('src/w-desk.mjs',[
 ("<span class=\"grow\">CPU, last 10 minutes</span><b>${pc.cpu} %</b><div>","<span class=\"grow\">CPU <span class=\"hint\">last 10 minutes, highest ${pc.cpu * 2 + 13} %</span></span><b>${pc.cpu} %</b><div>"),
 ("{ w: 500, h: 72, fill: false, dot: false }","{ w: 500, h: 112, fill: false, dot: false }"),
 ("${row('Memory', `${pc.mem} of ${pc.memOf} GB`)}${row('Network', `${pc.down} MB/s`)}${row('Graphics', `${pc.gpu} %`)}${row('Disk', pc.alert ? '9 of 466 GB free' : '700 of 1800 GB free')}","${row('Memory', `${Math.round((pc.mem / pc.memOf) * 100)} %`)}${row('Graphics', `${pc.gpu} %`)}${row('Temperature', `${pc.temp} °C`)}${row('Network', `${pc.down} MB/s`)}${row('Disk', pc.alert ? '9 GB free' : '700 GB free')}"),
 ("LATELY.slice(0, 5)","LATELY"),
 ("${btn(`${ic('arrows-maximize')}Full screen`)}","${btn('Full screen')}"),
 (">Sharp text<",">Sharp<"),
 ("<span class=\"mono\">36 %</span><span class=\"hint\">4 min left</span>${act('player-pause', 'Pause')}${act('x', 'Cancel')}","<span class=\"hint\">4 min left</span>${act('player-pause', 'Pause')}${act('x', 'Cancel')}"),
])
sub('src/w-desk.css',[
 (".w .course div { flex: 0 0 100%; height: 72px;",".w .course div { flex: 0 0 100%; height: 112px;"),
 (".w .table li { display: flex; height: 32px;",".w .table li { display: flex; height: 36px;"),
 (".w .wide .rows li { height: 32px; }",".w .wide .rows li { height: 36px; }"),
 (".w .grid { display: grid; grid-template-columns: 1fr 1fr;",".w .grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));"),
 (".w .terms .on button { background: var(--soft); }",".w .terms .on button { background: var(--soft); border-radius: 0; } .w .terms li:not(.on) + .on button, .w .terms .on:first-child button { border-radius: var(--corner) var(--corner) 0 0; } .w .terms .on:has(+ :not(.on)) button { border-radius: 0 0 var(--corner) var(--corner); }"),
 (".w .float { position: absolute;",".w .float { position: absolute; z-index: 3;"),
])
