#!/usr/bin/env python3
"""Démarre le MCP en préservant le relais local Serve ou l’écoute Tailscale existante."""
import argparse
import os
import ipaddress
import subprocess
from pathlib import Path

def validate_ip(value):
    address=ipaddress.ip_address(value)
    if address not in ipaddress.ip_network('100.64.0.0/10'):raise ValueError('Une adresse IPv4 Tailscale locale 100.64.0.0/10 est requise')
    return str(address)

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--check',action='store_true');parser.add_argument('--direct',action='store_true',help='Écoute HTTP directe sur l’IP Tailscale au lieu du relais Serve');args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    result=subprocess.run(['tailscale','ip','-4'],check=True,capture_output=True,text=True)
    address=validate_ip(result.stdout.strip())
    env=root/'.env'
    if not env.is_file():parser.error('Initialisez votre installation et son .env avant de lancer Muse.')
    if args.check:print('Adresse Tailscale locale vérifiée :',address);return
    lines=env.read_text(encoding='utf-8').splitlines()
    configured=next((line.split('=',1)[1].strip().strip(chr(34)).strip(chr(39)) for line in lines if line.startswith('TAILSCALE_IP=')),'127.0.0.1')
    bind=address if args.direct else ('127.0.0.1' if configured=='127.0.0.1' else validate_ip(configured))
    lines=[line for line in lines if not line.startswith('TAILSCALE_IP=')]
    env.write_text('\n'.join(lines)+'\nTAILSCALE_IP='+bind+'\n',encoding='utf-8')
    subprocess.run(['docker','compose','--profile','muse','up','-d','--build','mcp-admin'],cwd=root,check=True,env={**os.environ,'TAILSCALE_IP':bind})
    if bind=='127.0.0.1':print('Relais local conservé. Vérifiez l’URL HTTPS privée avec : tailscale serve status')
    else:print('MCP privé disponible : http://'+bind+':8091/mcp')
    print('Configurez la règle Tailscale et les identifiants Muse selon docs/MUSE_TAILSCALE.md.')
if __name__=='__main__':main()
