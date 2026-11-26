"""Recharge le bot apres changement du token/compte depuis l'interface."""
import hashlib
import logging
import signal
import subprocess
import sys
import time
from common.db import bootstrap
from common.settings import get, invalidate

running=True

def stop(*args):
    global running
    running=False

def main():
    bootstrap()
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    child=None;last=None
    try:
        while running:
            invalidate()
            enabled=get('TELEGRAM_ENABLED','true')=='true' and bool(get('TELEGRAM_BOT_TOKEN')) and get('TELEGRAM_OWNER_ID','0')!='0'
            current=hashlib.sha256((get('TELEGRAM_BOT_TOKEN')+'|'+get('TELEGRAM_OWNER_ID')+'|'+str(enabled)).encode()).hexdigest()
            if child and (current!=last or not enabled):
                child.terminate()
                try:child.wait(timeout=15)
                except subprocess.TimeoutExpired:child.kill();child.wait()
                child=None
            if enabled and (child is None or child.poll() is not None):
                child=subprocess.Popen([sys.executable,'-m','app.bot'])
                logging.info('Bot demarre avec la configuration enregistree')
            last=current
            time.sleep(5)
    finally:
        if child and child.poll() is None:
            child.terminate()
            try:child.wait(timeout=15)
            except subprocess.TimeoutExpired:child.kill();child.wait()

if __name__=='__main__':
    logging.basicConfig(level=logging.INFO)
    main()
