# -*- coding: utf-8 -*-
"""CLI: python app_src\\run_cli.py --pdf R.pdf --cr CR.pdf --xlsx X.xlsx --out FOLDER [--template T.docx] [--model M]   (key: env ANTHROPIC_API_KEY)"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import engine

ap = argparse.ArgumentParser()
for a in ('--pdf', '--cr', '--xlsx', '--out'):
    ap.add_argument(a, required=True)
ap.add_argument('--template', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config', 'template.docx'))
ap.add_argument('--model', default='claude-opus-5-5')
a = ap.parse_args()
r = engine.run(a.pdf, a.cr, a.xlsx, a.template, a.out, os.environ.get('ANTHROPIC_API_KEY', ''), a.model)
print(r['docx'], r['notes'])
