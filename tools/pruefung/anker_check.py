"""Prüft Inhaltsverzeichnis-Anker `](#...)` in Markdown-Dateien gegen die Überschriften (GitHub-Schreibweise).
Aufruf: python tools/pruefung/anker_check.py docs/HANDBUCH.md [weitere.md ...]   (nur lesend)
"""
import re,sys
def slug(h):
    h=h.strip().lower()
    h=re.sub(r'[`*_]','',h)
    h=re.sub(r'[^\w\- ]','',h,flags=re.U)
    return h.replace(' ','-')
for f in sys.argv[1:]:
    t=open(f,encoding="utf-8").read()
    heads=[slug(m.group(2)) for m in re.finditer(r'^(#{1,6})\s+(.*)$',t,re.M)]
    refs=re.findall(r'\]\(#([^)]+)\)',t)
    miss=[r for r in refs if r not in heads]
    print(f,len(refs),"fehlend:",miss)
