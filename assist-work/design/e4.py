def sub(p, pairs):
    s=open(p).read()
    for a,b in pairs:
        assert a in s, (p, a[:90])
        s=s.replace(a,b)
    open(p,'w').write(s)
# ---- tokens: glass one can see, and a light mode with its own decisions
sub('tokens.css',[
 ("--page: #f4f4f5;","--page: #f6f6f7;"),("rgb(244 244 245 / 0.975)","rgb(246 246 247 / 0.975)"),
 ("--sep: #dcddde;","--sep: #dedfe1;"),
 ("  --pressed: color-mix(in srgb, var(--text) 13%, transparent);\n  --scrim: rgb(0 0 0 / 0.32);","  --pressed: color-mix(in srgb, var(--text) 13%, transparent);\n  --scrim: rgb(20 22 25 / 0.26);\n\n  /* A button. By day it is a white key with an edge, at night a lighter patch: grey on white would look switched off. */\n  --button-ground: #ffffff;\n  --button-edge: 0 0 0 1px rgb(0 0 0 / 0.1), 0 1px 2px rgb(0 0 0 / 0.06);\n  --chosen-ground: #ffffff;                                   /* the chosen part of a segmented control */\n  --chosen-edge: 0 0 0 1px rgb(0 0 0 / 0.06), 0 1px 3px rgb(0 0 0 / 0.14);"),
 ("--card-ground: rgb(255 255 255 / 0.72);\n  --card-edge: inset 0 0 0 1px rgb(0 0 0 / 0.06);","--card-ground: rgb(255 255 255 / 0.8);\n  --card-edge: 0 0 0 1px rgb(0 0 0 / 0.07), 0 1px 2px rgb(0 0 0 / 0.04);"),
 ("--bar-ground: rgb(252 252 253 / 0.76);","--bar-ground: rgb(255 255 255 / 0.56);"),
 ("--bar-blur: blur(20px);","--bar-blur: blur(14px) saturate(1.5);"),
 ("--sheet-ground: rgb(252 252 253 / 0.88);","--sheet-ground: rgb(255 255 255 / 0.66);"),
 ("--sheet-blur: blur(32px);","--sheet-blur: blur(24px) saturate(1.6);"),
 ("  --field-ground: var(--card);\n  --field-border: 1px solid color-mix(in srgb, var(--text) 45%, var(--card));","  /* Over the live picture nobody knows what lies below: dense enough for 4.5:1 over a white window, and only --text on it, never --hint. */\n  --over-ground: rgb(255 255 255 / 0.72);\n  --over-edge: inset 0 1px rgb(255 255 255 / 0.9), 0 0 0 1px rgb(0 0 0 / 0.1), 0 4px 16px rgb(0 0 0 / 0.18);\n  --over-blur: blur(10px) saturate(1.4);\n  --field-ground: var(--card);\n  --field-border: 1px solid color-mix(in srgb, var(--text) 45%, var(--card));"),
])
s=open('tokens.css').read()
for old,new in [
 ("--bar-ground: rgb(44 46 49 / 0.58);","--bar-ground: rgb(58 60 64 / 0.44);"),
 ("--bar-edge: inset 0 1px rgb(255 255 255 / 0.13), inset 0 0 0 1px rgb(255 255 255 / 0.05), 0 0 0 1px rgb(0 0 0 / 0.35), 0 8px 32px rgb(0 0 0 / 0.4);","--bar-edge: inset 0 1px rgb(255 255 255 / 0.2), inset 0 0 0 1px rgb(255 255 255 / 0.08), 0 0 0 1px rgb(0 0 0 / 0.4), 0 8px 32px rgb(0 0 0 / 0.45);"),
 ("--sheet-ground: rgb(38 40 43 / 0.84);","--sheet-ground: rgb(44 46 49 / 0.62);"),
 ("--sheet-edge: inset 0 1px rgb(255 255 255 / 0.13), inset 0 0 0 1px rgb(255 255 255 / 0.05), 0 0 0 1px rgb(0 0 0 / 0.35), 0 16px 48px rgb(0 0 0 / 0.5);","--sheet-edge: inset 0 1px rgb(255 255 255 / 0.2), inset 0 0 0 1px rgb(255 255 255 / 0.08), 0 0 0 1px rgb(0 0 0 / 0.4), 0 16px 48px rgb(0 0 0 / 0.5);\n    --over-ground: rgb(24 25 27 / 0.72);\n    --over-edge: inset 0 1px rgb(255 255 255 / 0.22), inset 0 0 0 1px rgb(255 255 255 / 0.1), 0 4px 16px rgb(0 0 0 / 0.4);\n    --button-ground: color-mix(in srgb, var(--text) 8%, transparent);\n    --button-edge: 0 0 transparent;\n    --chosen-ground: color-mix(in srgb, var(--text) 15%, transparent);\n    --chosen-edge: 0 0 transparent;"),
 ("--scrim: rgb(0 0 0 / 0.56);","--scrim: rgb(0 0 0 / 0.44);"),
]:
    assert s.count(old)==2,(s.count(old),old[:60]); s=s.replace(old,new)
# both dark blocks hold the same values; indentation of the second one
head,tail=s.split(":root[data-theme='dark'] {",1)
tail='\n'.join((l[2:] if l.startswith('    --') else l) for l in tail.split('\n'))
open('tokens.css','w').write(head+":root[data-theme='dark'] {"+tail)
sub('src/w.css',[
 (".w .btn { display: flex; align-items: center; justify-content: center; height: 44px; padding: 0 12px; border-radius: var(--corner); background: var(--soft);",".w .btn { display: flex; align-items: center; justify-content: center; height: 44px; padding: 0 12px; border-radius: var(--corner); background: var(--button-ground); box-shadow: var(--button-edge);"),
 (".w .btn.main { background: var(--text);",".w .btn.main { box-shadow: none; background: var(--text);"),
 (".w .bar { display: block; height: 2px;",".w .over { background: var(--over-ground); box-shadow: var(--over-edge); backdrop-filter: var(--over-blur); color: var(--text); }\n.w .open { position: absolute; z-index: 1; left: 8px; bottom: 8px; height: 28px; padding: 0 10px; display: flex; align-items: center; border-radius: var(--corner); font-weight: 500; }\n.w .bar { display: block; height: 2px;"),
 (".w .map { position: absolute;",".w .topbar2 { position: absolute; z-index: 4; left: 8px; right: 8px; top: 40px; height: 44px; padding: 0; border-radius: var(--corner-card); } .w .topbar2 .ib, .w .topbar2 .which { color: var(--text); }\n.w .on-pic { position: absolute; z-index: 4; inset: 0 0 auto; color: #fff; }\n.w .map { position: absolute;"),
])
sub('src/w-desk.css',[
 (".w .seg .on { background: var(--pressed);",".w .seg .on { background: var(--chosen-ground); box-shadow: var(--chosen-edge);"),
 (".w .pc .go { display: grid; grid-template-columns: repeat(4, 1fr);",".w .pc .go { display: grid; grid-template-columns: repeat(3, 1fr);"),
])
sub('src/w-more.css',[(".w .btn.plain { background: none;",".w .btn.plain { background: none; box-shadow: none;")])
# ---- Home: the picture says what it opens
OPEN='<span class="open over">Screen</span>'
sub('src/w-phone.mjs',[
 ("${shot(PICTURE[pc.id])}</button><div class=\"who\">","${shot(PICTURE[pc.id])}"+OPEN+"</button><div class=\"who\">"),
 ("function screen(close) {","const headOf = (cls) => `<header class=\"top ${cls}\">${back}${name('mercy', `<button type=\"button\" class=\"which\" aria-label=\"Another monitor\">Samsung${ic('chevron-down')}</button>`)}${act('arrows-maximize', 'Full screen')}</header>`;\n// When the picture is large it runs up to the edge of the phone, and the line above lies on it as glass.\nfunction screen(close) {"),
 ("return `<main class=\"phone\" style=\"--pad:${close ? '17%' : 'calc(100% - 100vw * 9 / 16)'}\">${status()}<header class=\"top\">${back}${name('mercy', `<button type=\"button\" class=\"which\" aria-label=\"Another monitor\">Samsung${ic('chevron-down')}</button>`)}${act('arrows-maximize', 'Full screen')}</header>`",
  "return `<main class=\"phone\" style=\"--pad:${close ? '17%' : 'calc(100% - 100vw * 9 / 16)'}\">${close ? `<div class=\"on-pic\">${status()}</div>${headOf('topbar2 over')}` : status() + headOf('')}`"),
 ("class=\"map glass\"","class=\"map over\""),
])
sub('src/w-desk.mjs',[
 ("${shot(PICTURE[pc.id])}</button><div class=\"who\">","${shot(PICTURE[pc.id])}"+OPEN+"</button><div class=\"who\">"),
 ("${btn('Screen')}${btn('Terminal')}","${btn('Terminal')}"),
])
