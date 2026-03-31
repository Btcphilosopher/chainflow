#!/usr/bin/env python3
"""
ChainFlow Demo Client — CLI tool for interacting with the platform API.
Demonstrates the full contract lifecycle: register → create → sign → milestone → payment.

Usage:
  python scripts/demo_client.py run-demo
  python scripts/demo_client.py list-contracts
  python scripts/demo_client.py show-contract <id>
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import httpx
import click
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich import box

BASE_URL = "http://localhost:8000"
console = Console()


class ChainFlowClient:
    def __init__(self):
        self.token = None
        self.client = httpx.AsyncClient(timeout=30.0)

    async def login(self, email, password):
        r = await self.client.post(f"{BASE_URL}/api/auth/token",
            data={"username": email, "password": password})
        data = r.json()
        if "access_token" in data:
            self.token = data["access_token"]
        return data

    def _h(self):
        h = {"Content-Type": "application/json"}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        return h

    async def create_contract(self, payload):
        r = await self.client.post(f"{BASE_URL}/api/contracts", json=payload, headers=self._h())
        return r.json()

    async def list_contracts(self, status=None):
        url = f"{BASE_URL}/api/contracts" + (f"?status={status}" if status else "")
        r = await self.client.get(url)
        return r.json()

    async def get_contract(self, cid):
        r = await self.client.get(f"{BASE_URL}/api/contracts/{cid}")
        return r.json()

    async def sign_contract(self, cid, sig_hex, pub_hex):
        r = await self.client.post(f"{BASE_URL}/api/contracts/{cid}/sign",
            json={"signature_hex": sig_hex, "public_key_hex": pub_hex}, headers=self._h())
        return r.json()

    async def update_milestone(self, cid, mid, status, notes=""):
        r = await self.client.patch(
            f"{BASE_URL}/api/contracts/{cid}/milestones/{mid}",
            json={"status": status, "notes": notes}, headers=self._h())
        return r.json()

    async def get_dashboard(self):
        r = await self.client.get(f"{BASE_URL}/api/analytics/dashboard")
        return r.json()

    async def risk_analysis(self, payload):
        r = await self.client.post(f"{BASE_URL}/api/contracts/ai/risk-analysis",
            json=payload, headers=self._h())
        return r.json()

    async def blockchain_status(self):
        r = await self.client.get(f"{BASE_URL}/api/contracts/blockchain/status")
        return r.json()

    async def close(self):
        await self.client.aclose()


def print_contracts_table(contracts):
    t = Table(box=box.SIMPLE_HEAVY, border_style="dim blue", header_style="bold #00d4ff")
    t.add_column("CONTRACT #", style="bold cyan", no_wrap=True)
    t.add_column("ROUTE", max_width=35)
    t.add_column("VALUE USD", justify="right")
    t.add_column("STATUS")
    t.add_column("RISK")
    t.add_column("PROGRESS")
    sc = {"active":"bold green","in_transit":"bold yellow","complete":"bold bright_green",
          "draft":"dim","pending_signatures":"bold blue","disputed":"bold red","partially_complete":"bold yellow"}
    rc = {"low":"green","medium":"yellow","high":"red","critical":"bold red"}
    for c in contracts:
        t.add_row(
            c.get("contract_number","—"),
            f"{c.get('origin','').split(',')[0]} → {c.get('destination','').split(',')[0]}",
            f"${c.get('cargo_value_usd',0):,.0f}",
            f"[{sc.get(c.get('status',''),'white')}]{c.get('status','—').upper()}[/]",
            f"[{rc.get(c.get('risk_level',''),'white')}]{c.get('risk_level','—').upper()}[/]",
            f"{c.get('progress_pct',0):.0f}%",
        )
    console.print(t)


@click.group()
def cli():
    """ChainFlow — Supply Chain Smart Contract CLI"""


@cli.command("run-demo")
def run_demo():
    """Full end-to-end demo walkthrough."""
    async def _run():
        console.print(Panel.fit(
            "[bold #f7931a]  CHAINFLOW  [/][bold #00d4ff]DEMO CLIENT[/]\n"
            "[dim]AI-Assisted Supply Chain Smart Contracts · Bitcoin · Lightning[/]",
            border_style="dim blue"))
        cf = ChainFlowClient()
        try:
            # Health
            console.rule("[bold cyan]1 / HEALTH CHECK")
            try:
                r = await cf.client.get(f"{BASE_URL}/api/health")
                h = r.json()
                console.print(f"  [green]✓[/] {h.get('app')} v{h.get('version')} · {h.get('bitcoin_network').upper()}")
            except Exception as e:
                console.print(f"  [red]✗ Server unreachable: {e}[/]\n  Start with: python main.py")
                return

            # Auth
            console.rule("[bold cyan]2 / AUTHENTICATE")
            with Progress(SpinnerColumn(), TextColumn("[cyan]{task.description}")) as p:
                t = p.add_task("Logging in …")
                result = await cf.login("alice@chainflow.io", "demo1234!")
                p.update(t, completed=100)
            if cf.token:
                console.print(f"  [green]✓[/] Authenticated as alice@chainflow.io")
            else:
                console.print(f"  [red]✗ Auth failed[/]"); return

            # Dashboard
            console.rule("[bold cyan]3 / DASHBOARD KPIs")
            dash = await cf.get_dashboard()
            kpis = Table(box=box.ROUNDED, border_style="dim blue", show_header=False)
            kpis.add_column("", style="dim", width=30)
            kpis.add_column("", style="bold")
            kpis.add_row("Total Contracts", str(dash.get("total_contracts", 0)))
            kpis.add_row("Active", f"[cyan]{dash.get('active_contracts', 0)}[/]")
            kpis.add_row("Completed", f"[green]{dash.get('completed_contracts', 0)}[/]")
            kpis.add_row("Settled (sats)", f"[#f7931a]{dash.get('total_settled_sats', 0):,}[/]")
            kpis.add_row("On-Time Rate", f"[green]{dash.get('on_time_rate', 0)*100:.1f}%[/]")
            console.print(kpis)

            # List contracts
            console.rule("[bold cyan]4 / CONTRACT REGISTRY")
            contracts = await cf.list_contracts()
            if contracts:
                print_contracts_table(contracts[:6])

            # Create contract
            console.rule("[bold cyan]5 / DEPLOY SMART CONTRACT")
            from datetime import datetime, timezone, timedelta
            dep = datetime.now(timezone.utc) + timedelta(days=3)
            arr = dep + timedelta(days=28)
            payload = {
                "title": "Demo — EV Battery Modules Shanghai→Hamburg",
                "origin": "Shanghai Pudong Port, China",
                "destination": "Hamburg CTA Terminal, Germany",
                "transport_mode": "sea",
                "cargo_description": "Automotive Parts — EV Battery Modules",
                "cargo_weight_kg": 38000,
                "cargo_value_usd": 480000,
                "payment_method": "lightning",
                "estimated_departure": dep.isoformat(),
                "estimated_arrival": arr.isoformat(),
                "incoterms": "CIF",
                "milestones": [
                    {"title": "Cargo Pickup & QC", "payment_pct": 10, "location": "Pudong Warehouse", "evidence_required": True},
                    {"title": "Port Departure — Shanghai", "payment_pct": 25, "location": "Shanghai Port"},
                    {"title": "Suez Canal Transit",        "payment_pct": 25, "location": "Suez Canal"},
                    {"title": "Hamburg Port Arrival",      "payment_pct": 30, "location": "Hamburg CTA"},
                    {"title": "Final Delivery to Buyer",   "payment_pct": 10, "location": "BMW Leipzig Plant"},
                ],
                "parties": [],
                "conditions": ["Auto-payment on milestone approval", "3-of-5 arbitration for disputes"],
            }
            with Progress(SpinnerColumn(), TextColumn("[cyan]Deploying + AI analysis …")) as p:
                t = p.add_task("")
                contract = await cf.create_contract(payload)
                p.update(t, completed=100)
            if "id" in contract:
                console.print(f"  [green]✓[/] [bold]{contract.get('contract_number')}[/] deployed")
                console.print(f"  [dim]Hash:  {contract.get('contract_hash')}[/]")
                console.print(f"  [dim]Risk:  {contract.get('risk_level', '').upper()}  |  AI: {contract.get('ai_summary', '')[:80]}…[/]")
            else:
                console.print(f"  [red]✗ Failed: {contract}[/]"); return

            # Sign
            console.rule("[bold cyan]6 / SIGN CONTRACT (Ed25519)")
            from backend.crypto_utils import generate_keypair, sign_message
            priv, pub = generate_keypair()
            sig = sign_message(contract.get("contract_hash", ""), priv)
            with Progress(SpinnerColumn(), TextColumn("[cyan]Broadcasting signature …")) as p:
                t = p.add_task("")
                sig_result = await cf.sign_contract(contract["id"], sig, pub)
                p.update(t, completed=100)
            console.print(f"  [green]✓[/] {sig_result.get('message', '')}")

            # Advance milestones
            console.rule("[bold cyan]7 / ADVANCE MILESTONES + TRIGGER PAYMENTS")
            detail = await cf.get_contract(contract["id"])
            for ms in detail.get("milestones", [])[:2]:
                with Progress(SpinnerColumn(), TextColumn(f"[cyan]{ms['title'][:45]} …")) as p:
                    t = p.add_task("")
                    res = await cf.update_milestone(contract["id"], ms["id"], "complete",
                                                     "Approved by supplier — all checks passed.")
                    p.update(t, completed=100)
                pmt = "  [yellow]⚡ PAYMENT TRIGGERED[/]" if res.get("payment_triggered") else ""
                console.print(f"  [green]✓[/] {ms['title'][:45]} → COMPLETE{pmt}")

            # AI risk
            console.rule("[bold cyan]8 / AI RISK ANALYSIS")
            with Progress(SpinnerColumn(), TextColumn("[cyan]Claude analyzing route risk …")) as p:
                t = p.add_task("")
                risk = await cf.risk_analysis({
                    "origin": "Shanghai Port, China",
                    "destination": "Hamburg Port, Germany",
                    "transport_mode": "sea",
                    "cargo_value_usd": 480000,
                    "cargo_description": "EV Battery Modules",
                })
                p.update(t, completed=100)
            lvl = risk.get("risk_level", "")
            rc = {"low":"green","medium":"yellow","high":"red","critical":"bold red"}.get(lvl,"white")
            console.print(f"  Score: [{rc}]{risk.get('risk_score',0)*100:.0f}/100 ({lvl.upper()})[/]")
            console.print(f"  [dim]{risk.get('summary','')[:120]}[/]")

            # Blockchain
            console.rule("[bold cyan]9 / BLOCKCHAIN STATUS")
            chain = await cf.blockchain_status()
            ln  = chain.get("lightning", {})
            btc = chain.get("bitcoin", {})
            console.print(f"  [yellow]⚡ LN:[/] {ln.get('alias')} | {ln.get('num_active_channels')} channels")
            console.print(f"  [#f7931a]₿  BTC:[/] Block {btc.get('blocks',0):,} | {btc.get('chain','').upper()}")

            console.rule("[bold green]DEMO COMPLETE")
            console.print(Panel(
                "[bold]ChainFlow running. Visit:[/]\n\n"
                "  [cyan]http://localhost:8000[/]        ← Dashboard\n"
                "  [cyan]http://localhost:8000/docs[/]   ← API Docs\n"
                "  [cyan]python scripts/demo_client.py list-contracts[/]",
                border_style="green", title="[bold green]✓ SUCCESS[/]"))
        finally:
            await cf.close()

    asyncio.run(_run())


@cli.command("list-contracts")
@click.option("--status", default=None, help="Filter by status")
def list_contracts_cmd(status):
    """List all contracts."""
    async def _run():
        cf = ChainFlowClient()
        try:
            contracts = await cf.list_contracts(status)
            if contracts:
                print_contracts_table(contracts)
                console.print(f"\n  [dim]Total: {len(contracts)}[/]")
            else:
                console.print("[dim]No contracts found.[/]")
        finally:
            await cf.close()
    asyncio.run(_run())


@cli.command("show-contract")
@click.argument("contract_id")
def show_contract_cmd(contract_id):
    """Show full JSON for a contract."""
    async def _run():
        cf = ChainFlowClient()
        try:
            c = await cf.get_contract(contract_id)
            console.print_json(json.dumps(c, default=str, indent=2))
        finally:
            await cf.close()
    asyncio.run(_run())


if __name__ == "__main__":
    cli()
