import asyncio
import secrets
import sys
import tempfile
import unittest
from pathlib import Path
import httpx
import uvicorn
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from saltzer.api import create
from saltzer.store import Register


class Integration(unittest.TestCase):
    def test_real_stdio(self):
        asyncio.run(asyncio.wait_for(self.flow(), 25))

    async def flow(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Register(Path(tmp)/"test.db")
            db.add("WT-1","A to B")
            db.add_refund("RF-1",84000)
            agent, reviewer = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            server = uvicorn.Server(uvicorn.Config(create(db,agent,reviewer),
                host="127.0.0.1", port=8765, log_level="error"))
            task = asyncio.create_task(server.serve())
            try:
                while not server.started:
                    await asyncio.sleep(.03)
                cfg = StdioServerParameters(command=sys.executable, args=["-m","saltzer.bridge"],
                                            env={"SALTZER_AGENT":agent})
                async with stdio_client(cfg) as (r,w), ClientSession(r,w) as session:
                    await session.initialize()
                    names = {t.name for t in (await session.list_tools()).tools}
                    self.assertEqual(names,{"record","shipment","request_status","propose_change"})

                    async def call(tool, **data):
                        res = await session.call_tool(tool, data)
                        self.assertFalse(res.isError, res.content)
                        return res.structuredContent

                    self.assertEqual((await call("record",ref="RF-1"))["cents"],84000)
                    refund = await call("propose_change",ref="RF-1",revision=0,action="refund",
                                        reason="Duplicate charge",idem="refund-one")
                    self.assertEqual((await call("request_status",request_id=refund["id"]))["required"],"supervisor")
                    load = await call("shipment",ref="WT-1")
                    proposal = await call("propose_change",ref="WT-1",revision=load["revision"],
                                          reason="Verify seal",action="hold",idem="test")
                    self.assertEqual(proposal["state"],"pending")
                    rid = proposal["id"]
                    async with httpx.AsyncClient(trust_env=False) as client:
                        res = await client.post(f"http://127.0.0.1:8765/requests/{rid}/decision",
                            headers={"Authorization":"Bearer "+reviewer},json={"decision":"approve"})
                        self.assertEqual(res.json()["state"],"applied")
                    result = await call("request_status",request_id=rid)
                    self.assertEqual([e["event"] for e in result["events"]],["proposed","applied"])
                    self.assertEqual((await call("shipment",ref="WT-1"))["status"],"held")
            finally:
                server.should_exit = True
                await task
