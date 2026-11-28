"""Prüft `OFFEN.md` gegen `entscheidungen/`: fehlende oder nicht verlinkte Dokumente, doppelte Nummern, Lücken.
Aufruf: python tools/pruefung/offen_check.py [Projektordner]   (nur lesend)
"""
import os
import re
import sys

os.chdir(sys.argv[1] if len(sys.argv) > 1 else ".")
t=open("OFFEN.md",encoding="utf-8").read()
verl=set(re.findall(r'\(entscheidungen/([^)]+\.md)\)',t))
dateien={f for f in os.listdir("entscheidungen") if f.endswith(".md")}-{"README.md","VORLAGE.md"}
print("in OFFEN verlinkt, Datei fehlt:",sorted(verl-dateien))
print("Datei vorhanden, nicht in OFFEN verlinkt:",sorted(dateien-verl))
ids=re.findall(r'^\|\s*(?:\[)?([ABC]\d+)\b',t,re.M)
print("IDs",len(ids),"doppelt:",[i for i in set(ids) if ids.count(i)>1])
nums=lambda p:sorted(int(i[1:]) for i in ids if i[0]==p)
for p in "ABC":
    n=nums(p); print(p,"fehlende Nummern im Bereich:",[x for x in range(1,max(n)+1) if x not in n])
