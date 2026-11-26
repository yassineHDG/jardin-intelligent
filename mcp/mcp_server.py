from common.settings import get as setting
"""Serveur MCP jardin interne. Les secrets ne sont jamais donnes au LLM."""
import os
from fastmcp import FastMCP
from common.db import bootstrap, Session, audit, put
from common.policy import authenticate, propose, confirm, owner_check
from common.status import status
from common.weather import forecast

mcp = FastMCP('Jardin simule')

@mcp.tool
async def get_soil_moisture(token: str, zone: str = '') -> dict:
    authenticate(token)
    data = status()
    return next((z for z in data['zones'] if z['id'] == zone), {}) if zone else data

@mcp.tool
async def get_water_tank_level(token: str) -> dict:
    authenticate(token)
    return {'litres': status()['tank_litres']}

@mcp.tool
async def get_weather_forecast(token: str) -> dict:
    authenticate(token)
    return forecast()

@mcp.tool
async def propose_irrigation(token: str, actor: str, zone: str) -> dict:
    authenticate(token)
    return propose(actor, zone, forecast())

@mcp.tool
async def start_irrigation(token: str, actor: str, proposal_id: str, approved: bool) -> dict:
    """Valide UNE proposition affichee. Appele seulement par le bouton Telegram lie a son ID."""
    authenticate(token)
    weather = forecast() if approved else None
    result = confirm(actor, proposal_id, approved, weather)
    if result['status'] == 'queued':
        # Le polling SQL du simulateur rattrape tout signal MQTT perdu.
        try:
            import paho.mqtt.publish as publish
            publish.single('jardin/commandes', payload=proposal_id, qos=1,
                           hostname=setting('MQTT_HOST', 'mosquitto'))
        except Exception:
            pass
    return result

@mcp.tool
async def refill_simulated_tank(token: str, actor: str, litres: float) -> dict:
    authenticate(token)
    owner_check(actor)
    if not 0 <= litres <= 100:
        raise ValueError('Niveau entre 0 et 100 litres')
    from common.db import value
    with Session.begin() as s:
        value(s, 'tank', lock=True)
        put(s, 'tank', litres)
        audit(s, 'reservoir_simule_regle', {'litres': litres}, actor)
    return {'litres': litres}

if __name__ == '__main__':
    bootstrap()
    mcp.run(transport='http', host='0.0.0.0', port=8000)
