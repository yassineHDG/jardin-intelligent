#!/usr/bin/env python3
"""Extrait seulement les lignes techniques d'une référence IA dans les logs Docker."""
import argparse
import re
import subprocess
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reference',required=True);p.add_argument('--hours',type=int,default=168)
    args=p.parse_args()
    if not re.fullmatch(r'[a-zA-Z0-9-]{6,40}',args.reference):p.error('Référence invalide')
    if not 1<=args.hours<=720:p.error('Heures : 1 à 720')
    result=subprocess.run(['docker','compose','logs','--no-color','--since',str(args.hours)+'h','app','admin'],
        cwd=Path(__file__).resolve().parents[1],check=True,capture_output=True,text=True,encoding='utf-8',errors='replace')
    matches=[line for line in result.stdout.splitlines() if 'reference='+args.reference in line and ('operation=' in line or 'error=' in line)]
    if matches:
        for line in matches:print(line)
        print('Comparer operation, http, error, reason, elapsed_ms et attempt. Aucune déduction de panne fournisseur sans ces mesures.')
    else:print('Référence absente des journaux conservés. Reproduisez une requête et consultez Diagnostic IA dans la V4.')
if __name__=='__main__':main()
