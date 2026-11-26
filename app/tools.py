from common.settings import get as setting
import os
from fastmcp import Client

async def call(name, google=False, **kwargs):
    enabled = setting('GOOGLE_ENABLED','false') if google else setting('MCP_GARDEN_ENABLED','true')
    if enabled != 'true':
        raise ValueError('Ce serveur MCP est desactive')
    url = setting('MCP_GOOGLE_URL' if google else 'MCP_URL',
                    'http://mcp-google:8000/mcp' if google else 'http://mcp:8000/mcp')
    async with Client(url, timeout=float(setting('MCP_TIMEOUT',40))) as client:
        result = await client.call_tool(name, {'token': setting('MCP_AUTH_TOKEN') or os.environ['INTERNAL_TOKEN'], **kwargs})
        if result.is_error:
            raise RuntimeError('Echec de l outil '+name)
        return result.data
