"""Baseline for the mcp-order pilot: catalog + order in-process on ONE BTC module (pre-split semantics, no btc_state);
memory (and knowledge) stay stdio as in production. Everything else is today's code."""
import sys
import core.mcp.servers as servers
from core.btc.mock_tools import load_btc_tools
from mcp_servers.catalog.server import btc_servers

real = servers.local_servers

def single_module(memory=True, env_overrides=None, knowledge=False):
    specs = real(memory=memory, env_overrides=env_overrides, knowledge=knowledge)
    specs.update(btc_servers(load_btc_tools()))  # fresh mock world per scenario, as a fresh subprocess was
    return specs

servers.local_servers = single_module
sys.argv = ["run_eval.py", *sys.argv[1:]]
import runpy
runpy.run_path("run_eval.py", run_name="__main__")
