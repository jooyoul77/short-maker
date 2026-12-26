import re,sys
x=open(sys.argv[1],encoding='utf-8',errors='replace').read()
for m in re.finditer(r'<node [^>]*>',x):
    s=m.group(0)
    g=lambda k:(re.search(r' '+k+r'="([^"]*)"',s) or [0,''])[1]
    print(g('class').split('.')[-1],g('resource-id'),len(g('text')),repr(g('text')[:40]),g('content-desc')[:30],g('bounds'),g('long-clickable'))
