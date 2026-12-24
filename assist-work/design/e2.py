def sub(p, pairs):
    s=open(p).read()
    for a,b in pairs:
        assert a in s, (p, a[:80])
        s=s.replace(a,b)
    open(p,'w').write(s)
sub('src/walls.py',[('integers(0, 7, (128, 128))','integers(0, 6, (256, 256))')])
sub('tokens.css',[('0 0 / 64px','0 0 / 128px'),('--code-line: #7d8288;','--code-line: #878c93;')])
sub('src/base.css',[('grain.png) 0 0 / 64px','grain.png) 0 0 / 128px')])
sub('src/w.css',[
 ('.w.p-home .scroll { flex: 1; min-height: 0; overflow: hidden; padding: 8px 16px 0; }','.w.p-home .scroll { flex: 1; min-height: 0; overflow: hidden; padding: 0 16px; margin-bottom: -20px; mask: linear-gradient(#000 calc(100% - 60px), transparent calc(100% - 24px)); }'),
 ('.w section { margin-top: 24px; }','.w section { margin-top: 20px; }'),
 ('.w.p-files .files { flex: 1; min-height: 0; overflow: hidden; }','.w.p-files .files { flex: 1; min-height: 0; overflow: hidden; mask: linear-gradient(#000 calc(100% - 100px), transparent calc(100% - 40px)); }'),
])
sub('src/w-desk.css',[('.w .pcs button:not(.on) .sign { opacity: .7; }','.w .pcs button:not(.on) .sign { opacity: .82; }')])
