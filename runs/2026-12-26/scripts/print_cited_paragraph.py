import sys
sys.path.insert(0, sys.argv[1])
from citebench.rag import chunk_paragraphs
txt = open(sys.argv[2], encoding='utf-8').read()
for c in chunk_paragraphs(txt):
    if c.para == int(sys.argv[3]): print(c.para, c.text)
