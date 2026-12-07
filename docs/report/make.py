# -*- coding: utf-8 -*-
import os, sys, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_report import build, to_pdf, marker
from content_a import BLOCKS_A
from content_b import BLOCKS_B

HERE = os.path.dirname(os.path.abspath(__file__))

def pages_of(pdf):
    txt = subprocess.run(['pdftotext','-layout',os.path.join(HERE,pdf),'-'],
                         capture_output=True, text=True, check=True).stdout
    return txt.split('\f')

def find_pages(pdf, heads, skip_toc=True):
    pages = pages_of(pdf)
    start = 0
    if skip_toc:
        for i, pg in enumerate(pages[:4]):
            if 'المحتويات' in pg:
                start = i + 1
                break
    out = {}
    for num, title in heads:
        needle = marker(num)
        for i, page in enumerate(pages, 1):
            if needle in page:
                out[num] = i
                break
    return out

blocks = BLOCKS_A + BLOCKS_B
heads = [(b[2], b[1]) for b in blocks if b[0] == 'h1']

d1 = build(blocks, None, out="pass1.docx")
p1 = to_pdf(d1)
pages = find_pages(p1, heads)
print("pass1:", pages, "total", len(pages_of(p1))-1)
toc_pages = {num: str(pg) for num, pg in pages.items()}
d2 = build(blocks, toc_pages, out="المرجع_التقني_v2.docx")
p2 = to_pdf(d2)
pages2 = find_pages(p2, heads)
print("pass2:", pages2, "total", len(pages_of(p2))-1)
print("mismatch:", {k:(toc_pages.get(k), pages2.get(k)) for k in pages2 if toc_pages.get(k)!=str(pages2.get(k))})
print("pdf:", p2)
